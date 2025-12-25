import os
import re
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Line, Page


# ================== Q_SYS 日志处理函数 ==================
def extract_qsys_data(log_content):
    """
    从Q_SYS日志内容中提取CPU和内存使用数据

    参数:
    log_content (str): 日志文件内容

    返回:
    list: 包含提取数据的字典列表
    """
    data = []
    lines = log_content.splitlines()

    for i, line in enumerate(lines):
        # 查找时间戳行
        if "Computing times..." in line:
            date_time_match = re.search(r'(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})', line)
            if not date_time_match:
                continue

            date, time_point = date_time_match.groups()

            # 初始化数据结构
            cpu_idle_data = {f"CPU  {j} Idle": None for j in range(8)}
            memory_total = None
            memory_avail = None

            # 从当前行开始向下查找CPU和内存数据
            for j in range(i + 1, len(lines)):
                # 提取CPU空闲率
                for k in range(8):
                    if f"CPU  {k} Idle" in lines[j] and cpu_idle_data[f"CPU  {k} Idle"] is None:
                        idle_match = re.search(r'CPU  \d+ Idle: (\d+\.\d+)%', lines[j])
                        if idle_match:
                            cpu_idle_data[f"CPU  {k} Idle"] = float(idle_match.group(1))

                # 提取内存信息
                if "Memory: " in lines[j] and memory_total is None:
                    memory_match = re.search(r'Memory: (\d+M) total, (\d+M) avail', lines[j])
                    if memory_match:
                        memory_total = int(memory_match.group(1).replace('M', ''))
                        memory_avail = int(memory_match.group(2).replace('M', ''))

                # 当所有需要的数据都已提取完成时退出循环
                if all(value is not None for value in cpu_idle_data.values()) and memory_total is not None:
                    break

            # 构建数据行并添加到结果列表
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
    """
    分析指定目录下的Q_SYS日志文件

    参数:
    target_path (str): 日志文件所在目录路径

    返回:
    pandas.DataFrame: 包含所有Q_SYS日志数据的DataFrame
    """
    all_data = []

    # 遍历目录中的所有文件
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

    # 转换为DataFrame并处理数据
    df = pd.DataFrame(all_data)
    if not df.empty:
        # 计算系统CPU使用率
        cpu_columns = [f"CPU  {i} Idle" for i in range(8)]
        df['%CPU'] = (1 - df[cpu_columns].sum(axis=1) / 800) * 100
        # 调整列顺序，将%CPU放在CPU 7 Idle之后
        df.insert(df.columns.get_loc('CPU  7 Idle') + 1, '%CPU', df.pop('%CPU'))
        # 格式化%CPU列为百分比形式
        df['%CPU'] = df['%CPU'].map('{:.2f}%'.format)

    return df


def parse_log_line(line):
    """
    解析单个日志行，提取进程内存使用信息

    参数:
    line (str): 日志行内容

    返回:
    list: 包含解析数据的列表，如果解析失败返回None
    """
    # 清理并分割日志行
    line = line.replace('|', '').strip()
    parts = [part for part in line.split() if part]

    try:
        # 提取各字段数据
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
    """
    分析指定目录下的其他类型日志文件（进程CPU和内存日志）

    参数:
    target_path (str): 日志文件所在目录路径

    返回:
    pandas.DataFrame: 包含所有其他日志数据的DataFrame
    """
    # 获取目标路径下所有相关日志文件
    q_log_files = [f for f in os.listdir(target_path) if f.startswith('mach_QNX_CPU_') and f.endswith('.log')]
    error_log_files = [f for f in os.listdir(target_path) if 'error' in f and f.endswith('.log')]

    q_all_data = []
    has_non_empty_error_log = False

    # 处理进程CPU日志文件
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

    # 检查error日志文件是否为空
    for log_file in error_log_files:
        file_path = os.path.join(target_path, log_file)
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                if file.read().strip():
                    has_non_empty_error_log = True
        except Exception as e:
            print(f"读取文件 {file_path} 时出错: {e}")

    # 处理进程内存日志文件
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

    # 定义表头
    q_headers = ['日期', '时间点', '进程id', '进程名称', 'MESC', 'PIDS', 'SYS', 'MEMORY', '%MEM']
    mem_headers = ['日期', '时间点', '进程名称', '进程id', 'AS(kb)', 'Total_mem(Mb)', 'Stack(kb)', 'Code(kb)',
                   'Data(kb)', 'Heap(kb)', 'Mapped_Mem(kb)', 'shared_Data(kb)', 'dma_ecc(kb)', 'mm_dma(kb)', 'dma(kb)']

    # 创建DataFrame
    q_df = pd.DataFrame(q_all_data, columns=q_headers) if q_all_data else pd.DataFrame()
    mem_df = pd.DataFrame(mem_all_data, columns=mem_headers) if mem_all_data else pd.DataFrame()

    # 对Total_mem(Mb)列进行单位转换处理
    if 'Total_mem(Mb)' in mem_df.columns:
        mem_df['Total_mem(Mb)'] = (mem_df['Total_mem(Mb)'] / 1024).round(2)

    # 合并数据
    combined_df = pd.concat([q_df, mem_df], axis=1)
    # 去除重复列
    combined_df = combined_df.loc[:, ~combined_df.columns.duplicated()]

    # 提示错误日志存在
    if has_non_empty_error_log:
        print("获取的性能日志存在异常，请排查是否缺失")

    return combined_df


def create_combined_chart(main_data, sys_data, title, main_cpu_col, main_mem_col, sys_cpu_col, sys_mem_col,
                          main_sys_col):
    """
    创建组合图表，展示系统和进程的CPU、内存及SYS指标（SYS值已处理）

    参数:
    main_data (pandas.DataFrame): 进程数据
    sys_data (pandas.DataFrame): 系统数据
    title (str): 图表标题
    main_cpu_col (str): 进程CPU列名
    main_mem_col (str): 进程内存列名
    sys_cpu_col (str): 系统CPU列名
    sys_mem_col (str): 系统内存列名
    main_sys_col (str): 进程SYS列名

    返回:
    pyecharts.charts.Line: 配置好的组合图表对象
    """
    # 组合日期和时间点作为横坐标
    xaxis_data = [f"{date} {time}" for date, time in zip(main_data['日期'], main_data['时间点'])]

    # 创建折线图
    line_chart = Line()
    line_chart.add_xaxis(xaxis_data=xaxis_data)

    # 处理SYS数据：除以8并保留两位小数
    if main_sys_col in main_data.columns:
        main_data = main_data.copy()  # 避免SettingWithCopyWarning
        main_data[main_sys_col] = (main_data[main_sys_col] / 8).round(2)

    # 添加进程CPU数据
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

    # 添加进程SYS数据（已处理）
    line_chart.add_yaxis(
        series_name="进程SYS",
        y_axis=main_data[main_sys_col].tolist(),
        label_opts=opts.LabelOpts(is_show=False),
        markline_opts=opts.MarkLineOpts(
            data=[
                opts.MarkLineItem(type_="max", name="最大值"),
                opts.MarkLineItem(type_="min", name="最小值"),
                opts.MarkLineItem(type_="average", name="平均值"),
            ]
        )
    )

    # 添加进程内存数据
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

    # 添加系统数据（如果存在）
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

    # 设置全局选项
    return line_chart.set_global_opts(
        title_opts=opts.TitleOpts(title=title),
        tooltip_opts=opts.TooltipOpts(trigger="axis"),
        toolbox_opts=opts.ToolboxOpts(is_show=True),
        xaxis_opts=opts.AxisOpts(type_="category", boundary_gap=False, axislabel_opts=opts.LabelOpts(rotate=45)),
        yaxis_opts=opts.AxisOpts(name="CPU%&MEM(M)"),
        datazoom_opts=[opts.DataZoomOpts()],
    )


def generate_html_report(q_df, qsys_df, target_path):
    """
    生成HTML报告，包含性能数据可视化图表（SYS值已处理）

    参数:
    q_df (pandas.DataFrame): 进程数据
    qsys_df (pandas.DataFrame): 系统数据
    target_path (str): 报告保存路径
    """
    page = Page(layout=Page.SimplePageLayout)  # 使用简单垂直布局

    try:
        # 处理Q侧合并图表
        if q_df is not None and not qsys_df.empty:
            # 转换百分比列数据类型
            columns_to_strip = ['PIDS', 'SYS', '%CPU']
            for col in columns_to_strip:
                if col in q_df.columns:
                    q_df[col] = q_df[col].str.rstrip('%').astype(float)
                if col in qsys_df.columns:
                    qsys_df[col] = qsys_df[col].str.rstrip('%').astype(float)

            # 创建组合图表（SYS值已除以8）
            q_combined_chart = create_combined_chart(
                main_data=q_df,
                sys_data=qsys_df,
                title="Q侧性能综合指标（SYS/8）",
                main_cpu_col='PIDS',
                main_mem_col='Total_mem(Mb)',
                sys_cpu_col='%CPU',
                sys_mem_col='Memory-avail',
                main_sys_col='SYS'
            )
            page.add(q_combined_chart)

        # 生成HTML文件
        html_path = os.path.join(target_path, 'q_side_performance.html')
        page.render(html_path)
        print(f"可视化报告已保存为 {html_path}（SYS值已统一除以8）")

    except Exception as e:
        print(f"生成可视化报告时出错: {e}")


# ================== 主函数 ==================
def main(target_path):
    """
    主函数，协调执行整个日志分析和报告生成流程

    参数:
    target_path (str): 日志文件所在目录路径
    """
    # 处理Q侧日志
    qsys_df = analyze_qsys_logs(target_path)
    # 处理其他日志
    q_df = analyze_other_logs(target_path)

    # 数据清理和格式化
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
    # 设置目标路径
    target_path = r'D:\dms3_project\性能测试\日志获取\V0.0.3性能工具\cpu_log'  # 替换为实际路径
    main(target_path)