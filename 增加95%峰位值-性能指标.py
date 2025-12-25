import os
import re
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Line, Page


# ================== 工具函数 ==================
def clean_percent_value(value):
    """清理带百分号的数值，转换为浮点数"""
    if isinstance(value, str):
        # 移除所有非数字和小数点的字符
        cleaned = re.sub(r'[^\d.]', '', value)
        try:
            return float(cleaned)
        except ValueError:
            return None
    elif isinstance(value, (int, float)):
        return float(value)
    else:
        return None


# ================== 日志处理函数 ==================
def extract_qsys_data(log_content):
    """从Q_SYS日志提取CPU和内存数据"""
    data = []
    lines = log_content.splitlines()

    for i, line in enumerate(lines):
        if "Computing times..." in line:
            date_time_match = re.search(r'(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})', line)
            if not date_time_match:
                continue

            date, time_point = date_time_match.groups()
            cpu_idle_data = {f"CPU  {j} Idle": None for j in range(8)}
            memory_total = None
            memory_avail = None

            for j in range(i + 1, len(lines)):
                for k in range(8):
                    if f"CPU  {k} Idle" in lines[j] and cpu_idle_data[f"CPU  {k} Idle"] is None:
                        idle_match = re.search(r'CPU  \d+ Idle: (\d+\.\d+)%', lines[j])
                        if idle_match:
                            cpu_idle_data[f"CPU  {k} Idle"] = float(idle_match.group(1))

                if "Memory: " in lines[j] and memory_total is None:
                    memory_match = re.search(r'Memory: (\d+M) total, (\d+M) avail', lines[j])
                    if memory_match:
                        memory_total = int(memory_match.group(1).replace('M', ''))
                        memory_avail = int(memory_match.group(2).replace('M', ''))

                if all(value is not None for value in cpu_idle_data.values()) and memory_total is not None:
                    break

            row = {
                "日期": date,
                "时间点": time_point,
                **cpu_idle_data,
                "Memory-total": memory_total,
                "Memory-avail": memory_avail
            }
            data.append(row)

    return data


def analyze_qsys_logs(target_path):
    """分析Q_SYS日志文件"""
    all_data = []
    for root, dirs, files in os.walk(target_path):
        for file in files:
            if "SYS_Qnx_" in file and file.endswith('.log'):
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        log_content = f.read()
                    data = extract_qsys_data(log_content)
                    all_data.extend(data)
                except Exception as e:
                    print(f"读取Q_SYS文件 {file_path} 时出错: {e}")

    df = pd.DataFrame(all_data)
    if not df.empty:
        cpu_columns = [f"CPU  {i} Idle" for i in range(8)]
        df['%CPU'] = (1 - df[cpu_columns].sum(axis=1) / 800) * 100
        df.insert(df.columns.get_loc('CPU  7 Idle') + 1, '%CPU', df.pop('%CPU'))
        df['%CPU'] = df['%CPU'].map('{:.2f}%'.format)

    return df


def parse_log_line(line):
    """解析进程内存日志行"""
    line = line.replace('|', '').strip()
    parts = [part for part in line.split() if part]

    try:
        date = parts[0]
        time = parts[1]
        name = parts[2]
        pid = int(parts[3])
        AS = int(parts[4])
        Total_mem = int(parts[5])
        Stack = int(parts[6])
        Code = int(parts[7].replace('(bytes)', ''))
        Data = int(parts[8])
        Heap = int(parts[9])
        Mapped_Mem = int(parts[10])
        shared_Data = int(parts[11])
        dma_ecc = int(parts[12])
        mm_dma = int(parts[13])
        dma = int(parts[14])

        return [date, time, name, pid, AS, Total_mem, Stack, Code, Data, Heap, Mapped_Mem, shared_Data, dma_ecc, mm_dma,
                dma]
    except (IndexError, ValueError) as e:
        print(f"解析日志行时出错: {line} - 错误: {e}")
        return None


def analyze_other_logs(target_path):
    """分析进程CPU和内存日志"""
    q_log_files = [f for f in os.listdir(target_path) if f.startswith('mach_QNX_CPU_') and f.endswith('.log')]
    error_log_files = [f for f in os.listdir(target_path) if 'error' in f and f.endswith('.log')]

    q_all_data = []
    has_non_empty_error_log = False

    for log_file in q_log_files:
        file_path = os.path.join(target_path, log_file)
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                lines = file.readlines()
                for line in lines:
                    columns = line.strip().split()
                    q_all_data.append(columns)
        except Exception as e:
            print(f"读取文件 {file_path} 时出错: {e}")

    for log_file in error_log_files:
        file_path = os.path.join(target_path, log_file)
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                if file.read().strip():
                    has_non_empty_error_log = True
        except Exception as e:
            print(f"读取文件 {file_path} 时出错: {e}")

    mem_all_data = []
    for root, dirs, files in os.walk(target_path):
        for file in files:
            if 'mach_QNX_MEM_' in file and file.endswith('.log'):
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, 'r') as f:
                        for line in f:
                            if line.strip():
                                data = parse_log_line(line)
                                if data is not None:
                                    mem_all_data.append(data)
                except Exception as e:
                    print(f"读取文件 {file_path} 时出错: {e}")

    q_headers = ['日期', '时间点', '进程id', '进程名称', 'MESC', 'PIDS', 'SYS', 'MEMORY', '%MEM']
    mem_headers = ['日期', '时间点', '进程名称', '进程id', 'AS(kb)', 'Total_mem(Mb)', 'Stack(kb)', 'Code(kb)',
                   'Data(kb)', 'Heap(kb)', 'Mapped_Mem(kb)', 'shared_Data(kb)', 'dma_ecc(kb)', 'mm_dma(kb)', 'dma(kb)']

    q_df = pd.DataFrame(q_all_data, columns=q_headers) if q_all_data else pd.DataFrame()
    mem_df = pd.DataFrame(mem_all_data, columns=mem_headers) if mem_all_data else pd.DataFrame()

    if 'Total_mem(Mb)' in mem_df.columns:
        mem_df['Total_mem(Mb)'] = (mem_df['Total_mem(Mb)'] / 1024).round(2)

    combined_df = pd.concat([q_df, mem_df], axis=1)
    combined_df = combined_df.loc[:, ~combined_df.columns.duplicated()]

    # 专门处理带百分号的列
    percent_columns = ['%MEM', 'PIDS', 'SYS']  # 可能包含百分号的列
    for col in percent_columns:
        if col in combined_df.columns:
            combined_df[col] = combined_df[col].apply(clean_percent_value)

    if has_non_empty_error_log:
        print("获取的性能日志存在异常，请排查是否缺失")

    return combined_df


# ================== 图表生成函数 ==================
def create_combined_chart(main_data, sys_data, title):
    """创建完全兼容旧版本的组合图表"""
    # 准备X轴数据
    xaxis_data = [f"{date} {time}" for date, time in zip(main_data['日期'], main_data['时间点'])]
    line_chart = Line()
    line_chart.add_xaxis(xaxis_data=xaxis_data)

    # 计算进程SYS的95%分位峰值
    p95_sys = None
    if 'SYS' in main_data.columns:
        main_data = main_data.copy()
        # 确保SYS是数值类型
        main_data['SYS'] = main_data['SYS'].apply(clean_percent_value)
        main_data['SYS'] = (main_data['SYS'] / 8).round(2)  # SYS值处理
        valid_sys_data = main_data['SYS'].dropna()
        if not valid_sys_data.empty:
            p95_sys = valid_sys_data.quantile(0.95)  # 核心计算逻辑

    # 添加进程CPU曲线及标记线
    if 'PIDS' in main_data.columns:
        # 清理CPU数据
        main_data['PIDS'] = main_data['PIDS'].apply(clean_percent_value)
        line_chart.add_yaxis(
            series_name="进程CPU",
            y_axis=main_data['PIDS'].tolist(),
            label_opts=opts.LabelOpts(is_show=False),
            markline_opts=opts.MarkLineOpts(
                data=[
                    opts.MarkLineItem(type_="max", name="最大值"),
                    opts.MarkLineItem(type_="min", name="最小值"),
                    opts.MarkLineItem(type_="average", name="平均值"),
                ]
            )
        )

    # 添加进程SYS曲线及所有标记线（含95%分位和阈值）
    if 'SYS' in main_data.columns and not main_data['SYS'].empty:
        # 整合所有标记线数据
        sys_marklines = [
            opts.MarkLineItem(type_="max", name="最大值"),
            opts.MarkLineItem(type_="min", name="最小值"),
            opts.MarkLineItem(type_="average", name="平均值"),
            opts.MarkLineItem(type_="value", name="阈值4.23", y=4.23)  # 阈值线
        ]
        # 添加95%分位峰值标记线
        if p95_sys is not None:
            sys_marklines.append(
                opts.MarkLineItem(name=f"95%分位: {p95_sys:.2f}", y=p95_sys)
            )

        line_chart.add_yaxis(
            series_name="进程SYS",
            y_axis=main_data['SYS'].tolist(),
            label_opts=opts.LabelOpts(is_show=False),
            markline_opts=opts.MarkLineOpts(data=sys_marklines)
        )

    # 添加进程内存曲线
    if 'Total_mem(Mb)' in main_data.columns:
        line_chart.add_yaxis(
            series_name="进程MEM",
            y_axis=main_data['Total_mem(Mb)'].tolist(),
            label_opts=opts.LabelOpts(is_show=False),
            markline_opts=opts.MarkLineOpts(
                data=[
                    opts.MarkLineItem(type_="max", name="最大值"),
                    opts.MarkLineItem(type_="min", name="最小值"),
                    opts.MarkLineItem(type_="average", name="平均值"),
                ]
            )
        )

    # 添加系统CPU曲线
    if not sys_data.empty and '%CPU' in sys_data.columns:
        sys_data = sys_data.sort_values(by=['日期', '时间点'])
        # 清理系统CPU数据
        sys_data['%CPU'] = sys_data['%CPU'].apply(clean_percent_value)
        line_chart.add_yaxis(
            series_name="系统CPU",
            y_axis=sys_data['%CPU'].tolist(),
            label_opts=opts.LabelOpts(is_show=False),
            markline_opts=opts.MarkLineOpts(
                data=[
                    opts.MarkLineItem(type_="max", name="最大值"),
                    opts.MarkLineItem(type_="min", name="最小值"),
                    opts.MarkLineItem(type_="average", name="平均值"),
                ]
            )
        )
        # 添加系统内存曲线
        if 'Memory-avail' in sys_data.columns:
            line_chart.add_yaxis(
                series_name="系统MEM",
                y_axis=sys_data['Memory-avail'].tolist(),
                label_opts=opts.LabelOpts(is_show=False),
                markline_opts=opts.MarkLineOpts(
                    data=[
                        opts.MarkLineItem(type_="max", name="最大值"),
                        opts.MarkLineItem(type_="min", name="最小值"),
                        opts.MarkLineItem(type_="average", name="平均值"),
                    ]
                )
            )

    # 设置全局配置
    line_chart.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        tooltip_opts=opts.TooltipOpts(trigger="axis"),
        toolbox_opts=opts.ToolboxOpts(is_show=True),
        xaxis_opts=opts.AxisOpts(
            type_="category",
            boundary_gap=False,
            axislabel_opts=opts.LabelOpts(rotate=45)
        ),
        yaxis_opts=opts.AxisOpts(name="CPU%&MEM(M)"),
        datazoom_opts=[opts.DataZoomOpts()]
    )
    return line_chart


# ================== 报告生成函数 ==================
def generate_html_report(q_df, qsys_df, target_path):
    """生成HTML报告"""
    page = Page(layout=Page.SimplePageLayout)
    try:
        if not q_df.empty and not qsys_df.empty:
            # 数据类型转换 - 专门处理带百分号的列
            for col in ['PIDS', 'SYS', '%MEM']:
                if col in q_df.columns:
                    q_df[col] = q_df[col].apply(clean_percent_value)

            if '%CPU' in qsys_df.columns:
                qsys_df['%CPU'] = qsys_df['%CPU'].apply(clean_percent_value)

            # 创建图表
            chart = create_combined_chart(
                main_data=q_df,
                sys_data=qsys_df,
                title="Q侧性能综合指标"
            )
            page.add(chart)

        # 保存报告
        html_path = os.path.join(target_path, 'q_side_performance.html')
        page.render(html_path)
        print(f"可视化报告已保存为 {html_path}")

    except Exception as e:
        print(f"生成可视化报告时出错: {e}")


# ================== 主函数 ==================
def main(target_path):
    """主函数入口"""
    # 分析日志
    qsys_df = analyze_qsys_logs(target_path)
    q_df = analyze_other_logs(target_path)

    # 数据清洗 - 处理带百分号的列
    if not qsys_df.empty and '%CPU' in qsys_df.columns:
        qsys_df['%CPU'] = qsys_df['%CPU'].apply(clean_percent_value)
        qsys_df = qsys_df[qsys_df['%CPU'] >= 0]
        qsys_df['%CPU'] = qsys_df['%CPU'].map('{:.2f}%'.format)

    # 保存Excel
    output_path = os.path.join(target_path, 'QNX_SYS_PROGRESS_CPU_MEM.xlsx')
    with pd.ExcelWriter(output_path, engine='openpyxl', mode='w') as writer:
        if not qsys_df.empty:
            qsys_df.to_excel(writer, sheet_name='系统性能数据', index=False)
        if not q_df.empty:
            q_df.to_excel(writer, sheet_name='进程性能数据', index=False)

    print(
        f"数据已写入 {output_path}，包含{'系统和进程' if not qsys_df.empty and not q_df.empty else '系统' if not qsys_df.empty else '进程'}性能数据")
    generate_html_report(q_df, qsys_df, target_path)


if __name__ == "__main__":
    target_path = r"E:\环境准备\0818-台架发版验证-V0.18.0\V0.0.3性能工具\cpu_log"  # 替换为实际路径
    main(target_path)
