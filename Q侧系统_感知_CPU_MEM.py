import os
import re
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Line, Page


# ================== Q_SYS 日志处理函数 ==================
def extract_qsys_data(log_content):
    data = []
    lines = log_content.splitlines()
    for i, line in enumerate(lines):
        if "Computing times..." in line:
            date_time = re.search(r'(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})', line).groups()
            date, time_point = date_time
            cpu_idle_data = {f"CPU  {j} Idle": None for j in range(8)}
            memory_total = None
            memory_avail = None

            for j in range(i + 1, len(lines)):
                for k in range(8):
                    if f"CPU  {k} Idle" in lines[j] and cpu_idle_data[f"CPU  {k} Idle"] is None:
                        idle_percentage = re.search(r'CPU  \d+ Idle: (\d+\.\d+)%', lines[j]).group(1)
                        cpu_idle_data[f"CPU  {k} Idle"] = float(idle_percentage)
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
        # 计算Q侧指标
        cpu_columns = [f"CPU  {i} Idle" for i in range(8)]
        df['%CPU'] = (1 - df[cpu_columns].sum(axis=1) / 800) * 100
        df.insert(df.columns.get_loc('CPU  7 Idle') + 1, '%CPU', df.pop('%CPU'))
        df['%CPU'] = df['%CPU'].map('{:.2f}%'.format)
        # 去除 %MEM 列的计算和插入
        df = df.drop(columns=['%MEM'], errors='ignore')
    return df


def parse_log_line(line):
    # 去除多余的空格和分隔符 |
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
    except (IndexError, ValueError):
        print(f"Error parsing line: {line}")
        return None


def analyze_other_logs(target_path):
    # 获取目标路径下所有以 videoCore_QNX_CPU_ 开头的 .log 文件
    q_log_files = [f for f in os.listdir(target_path) if f.startswith('mach_QNX_CPU_') and f.endswith('.log')]
    # 获取目标路径下名字包含 "error" 的 .log 文件
    error_log_files = [f for f in os.listdir(target_path) if 'error' in f and f.endswith('.log')]

    q_all_data = []
    has_non_empty_error_log = False

    # 处理 videoCore_QNX_CPU_ 开头的日志文件
    for log_file in q_log_files:
        file_path = os.path.join(target_path, log_file)
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                lines = file.readlines()
                for line in lines:
                    # 假设数据以空格分隔，可根据实际情况修改分隔符
                    columns = line.strip().split()
                    q_all_data.append(columns)
        except Exception as e:
            print(f"读取文件 {file_path} 时出错: {e}")

    # 检查 error 日志文件是否为空
    for log_file in error_log_files:
        file_path = os.path.join(target_path, log_file)
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                if file.read().strip():
                    has_non_empty_error_log = True
        except Exception as e:
            print(f"读取文件 {file_path} 时出错: {e}")

    # 处理 videoCore_QNX_MEM_ 开头的日志文件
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
                    print(f"Error reading {file_path}: {e}")

    # 定义 Q 侧数据的表头
    q_headers = ['日期', '时间点', '进程id', '进程名称', 'MESC', 'PIDS', 'SYS', 'MEMORY', '%MEM']
    mem_headers = ['日期', '时间点', '进程名称', '进程id', 'AS(kb)', 'Total_mem(Mb)', 'Stack(kb)', 'Code(kb)',
                   'Data(kb)', 'Heap(kb)', 'Mapped_Mem(kb)', 'shared_Data(kb)', 'dma_ecc(kb)', 'mm_dma(kb)', 'dma(kb)']

    q_df = pd.DataFrame(q_all_data, columns=q_headers) if q_all_data else pd.DataFrame()
    mem_df = pd.DataFrame(mem_all_data, columns=mem_headers) if mem_all_data else pd.DataFrame()

    # 对 Total_mem(Mb) 列进行处理
    if 'Total_mem(Mb)' in mem_df.columns:
        mem_df['Total_mem(Mb)'] = (mem_df['Total_mem(Mb)'] / 1024).round(2)

    # 合并数据
    combined_df = pd.concat([q_df, mem_df], axis=1)
    # 去除重复列
    combined_df = combined_df.loc[:, ~combined_df.columns.duplicated()]

    if has_non_empty_error_log:
        print("获取的性能日志存在异常，请排查是否缺失")

    return combined_df


def create_combined_chart(main_data, sys_data, title, main_cpu_col, main_mem_col, sys_cpu_col, sys_mem_col):
    # 组合日期和时间点作为横坐标（使用主数据的时间轴，假设两者时间同步）
    xaxis_data = [f"{date} {time}" for date, time in zip(main_data['日期'], main_data['时间点'])]

    line_chart = Line()
    line_chart.add_xaxis(xaxis_data=xaxis_data)

    # 添加主数据的CPU和MEM系列
    line_chart.add_yaxis(
        series_name="进程CPU",
        y_axis=main_data[main_cpu_col].tolist(),
        label_opts=opts.LabelOpts(is_show=False),
        markline_opts=opts.MarkLineOpts(
            data=[
                opts.MarkLineItem(type_="max", name="最大值"),
                opts.MarkLineItem(type_="min", name="最小值"),
                opts.MarkLineItem(type_="average", name="平均值"),
            ]
        )
    )
    line_chart.add_yaxis(
        series_name="进程MEM",
        y_axis=main_data[main_mem_col].tolist(),
        label_opts=opts.LabelOpts(is_show=False),
        markline_opts=opts.MarkLineOpts(
            data=[
                opts.MarkLineItem(type_="max", name="最大值"),
                opts.MarkLineItem(type_="min", name="最小值"),
                opts.MarkLineItem(type_="average", name="平均值"),
            ]
        )
    )

    # 添加系统数据的CPU和MEM系列（如果存在系统数据）
    if not sys_data.empty:
        sys_data = sys_data.sort_values(by=['日期', '时间点'])  # 确保时间顺序一致
        line_chart.add_yaxis(
            series_name="系统CPU",
            y_axis=sys_data[sys_cpu_col].tolist(),
            label_opts=opts.LabelOpts(is_show=False),
            markline_opts=opts.MarkLineOpts(
                data=[
                    opts.MarkLineItem(type_="max", name="最大值"),
                    opts.MarkLineItem(type_="min", name="最小值"),
                    opts.MarkLineItem(type_="average", name="平均值"),
                ]
            )
        )
        line_chart.add_yaxis(
            series_name="系统MEM",
            y_axis=sys_data[sys_mem_col].tolist(),
            label_opts=opts.LabelOpts(is_show=False),
            markline_opts=opts.MarkLineOpts(
                data=[
                    opts.MarkLineItem(type_="max", name="最大值"),
                    opts.MarkLineItem(type_="min", name="最小值"),
                    opts.MarkLineItem(type_="average", name="平均值"),
                ]
            )
        )

    return line_chart.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        tooltip_opts=opts.TooltipOpts(trigger="axis"),
        toolbox_opts=opts.ToolboxOpts(is_show=True),
        xaxis_opts=opts.AxisOpts(type_="category", boundary_gap=False, axislabel_opts=opts.LabelOpts(rotate=45)),
        yaxis_opts=opts.AxisOpts(name="CPU%&MEM(M)"),
        datazoom_opts=[opts.DataZoomOpts()],
    )


def generate_html_report(q_df, qsys_df, target_path):
    page = Page(layout=Page.SimplePageLayout)  # 使用简单垂直布局
    try:
        # 处理Q侧合并图表（原"Q 侧性能指标展示"和"Q侧系统性能数据指标展示"）
        if q_df is not None and not qsys_df.empty:
            # 仅对包含百分号的列使用 .str.rstrip('%')
            columns_to_strip = ['PIDS', '%CPU']
            for col in columns_to_strip:
                if col in q_df.columns:
                    q_df[col] = q_df[col].str.rstrip('%').astype(float)
                if col in qsys_df.columns:
                    qsys_df[col] = qsys_df[col].str.rstrip('%').astype(float)

            q_combined_chart = create_combined_chart(
                main_data=q_df,
                sys_data=qsys_df,
                title="Q侧性能综合指标",
                main_cpu_col='PIDS',  # 假设Q侧原PIDS为CPU指标
                main_mem_col='Total_mem(Mb)',
                sys_cpu_col='%CPU',
                sys_mem_col='Memory-avail'
            )
            page.add(q_combined_chart)

        # 生成HTML文件路径
        html_path = os.path.join(target_path, 'q_side_performance.html')
        page.render(html_path)
        print(f"可视化报告已保存为 {html_path}（包含1张Q侧综合图表）")

    except Exception as e:
        print(f"生成可视化报告时出错: {e}")


# ================== 主函数 ==================
def main(target_path):
    # 处理Q侧日志
    qsys_df = analyze_qsys_logs(target_path)
    # 处理其他日志
    q_df = analyze_other_logs(target_path)

    if not qsys_df.empty:
        # 转换 %CPU 列的数据类型并删除小于 0 的行
        qsys_df['%CPU'] = qsys_df['%CPU'].str.rstrip('%').astype(float)
        qsys_df = qsys_df[qsys_df['%CPU'] >= 0]
        qsys_df['%CPU'] = qsys_df['%CPU'].map('{:.2f}%'.format)

    # 写入Excel
    output_path = os.path.join(target_path, 'QNX_SYS_PROGRESS_CPU_MEM.xlsx')
    with pd.ExcelWriter(output_path, engine='openpyxl', mode='w') as writer:
        if not qsys_df.empty:
            qsys_df.to_excel(writer, sheet_name='Q侧系统性能数据', index=False)
        if not q_df.empty:
            q_df.to_excel(writer, sheet_name='Q侧进程性能数据', index=False)

    print(
        f"数据已成功写入 {output_path}，包含{'系统' if not qsys_df.empty else ''}{'和进程' if not q_df.empty else ''}性能数据")

    # 生成 HTML 报告
    generate_html_report(q_df, qsys_df, target_path)


if __name__ == "__main__":
    target_path = r'D:\dms3_project\性能测试\日志获取\V0.0.3性能工具\cpu_log'  # 替换为实际路径
    main(target_path)
