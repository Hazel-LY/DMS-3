import re
import os
from datetime import datetime
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Line


def parse_log_timestamp(timestamp_str):
    """解析日志中的时间戳字符串为datetime对象"""
    try:
        return datetime.strptime(timestamp_str, "%b %d %H:%M:%S.%f")
    except ValueError:
        # 尝试其他可能的时间戳格式
        try:
            return datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S.%f")
        except ValueError as e:
            print(f"解析时间戳时出错: {timestamp_str}, 错误: {e}")
            return None


def calculate_time_diffs(log_file_path):
    """计算日志中相邻时间戳的差值（毫秒）"""
    if not os.path.exists(log_file_path):
        raise FileNotFoundError(f"文件不存在: {log_file_path}")

    time_diffs = []
    timestamps = []
    prev_timestamp = None
    all_lines = 0

    with open(log_file_path, 'r') as file:
        for line in file:
            all_lines += 1
            # 使用正则表达式提取时间戳
            match = re.match(r'^(\w+\s+\d+\s+\d+:\d+:\d+\.\d+)|^(\d{4}-\d{2}-\d{2} \d+:\d+:\d+\.\d+)', line)
            if match:
                timestamp_str = match.group(1) or match.group(2)
                current_timestamp = parse_log_timestamp(timestamp_str)

                if current_timestamp:
                    timestamps.append(current_timestamp)

                    if prev_timestamp:
                        # 计算时间差（毫秒）
                        diff_ms = (current_timestamp - prev_timestamp).total_seconds() * 1000
                        time_diffs.append(diff_ms)

                    prev_timestamp = current_timestamp

    return timestamps, time_diffs, all_lines


def generate_timeline_chart(timestamps, time_diffs, log_file_path, output_filename="timestamp_diffs.html"):
    """使用pyecharts生成时间戳差值的折线图，并保存到日志文件所在目录"""
    log_dir = os.path.dirname(os.path.abspath(log_file_path))
    output_file = os.path.join(log_dir, output_filename)

    timestamp_labels = [ts.strftime("%H:%M:%S.%f")[:-3] for ts in timestamps[1:]]

    line_chart = (
        Line()
        .add_xaxis(timestamp_labels)
        .add_yaxis(
            "时间间隔(ms)",
            time_diffs,
            label_opts=opts.LabelOpts(is_show=False),
            markpoint_opts=opts.MarkPointOpts(
                data=[
                    opts.MarkPointItem(type_="max", name="最大值"),
                    opts.MarkPointItem(type_="min", name="最小值"),
                ]
            ),
            markline_opts=opts.MarkLineOpts(
                data=[
                    opts.MarkLineItem(type_="average", name="平均值"),
                ]
            ),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(title=f"{os.path.basename(log_file_path)} 时间戳间隔分析"),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            xaxis_opts=opts.AxisOpts(
                name="时间",
                type_="category",
                axislabel_opts=opts.LabelOpts(rotate=45, interval="auto")
            ),
            yaxis_opts=opts.AxisOpts(name="间隔时间(ms)"),
            datazoom_opts=[opts.DataZoomOpts()],
            toolbox_opts=opts.ToolboxOpts(is_show=True)
        )
    )

    line_chart.render(output_file)
    print(f"图表已生成: {output_file}")
    return output_file


def analyze_fps_service_log(log_file_path):
    """分析FPS_service类型的日志文件并返回分析结果"""
    try:
        timestamps, time_diffs, all_lines = calculate_time_diffs(log_file_path)

        if not timestamps or not time_diffs:
            print(f"未能从日志文件中提取到有效的时间戳数据: {log_file_path}")
            return None, None

        # 计算统计信息
        if timestamps:
            start_time = timestamps[0]
            end_time = timestamps[-1]
            total_time_length = (end_time - start_time).total_seconds() * 1000  # ms

            avg_diff = sum(time_diffs) / len(time_diffs)
            threshold = avg_diff * 2

            # 收集异常时间点信息
            abnormal_records = []
            for i, diff in enumerate(time_diffs):
                if diff > threshold:
                    # 格式化为 "月-日 时:分:秒.毫秒"
                    abnormal_time = timestamps[i + 1].strftime("%m-%d %H:%M:%S.%f")[:-3]
                    abnormal_records.append({
                        '异常时间点': abnormal_time,
                        '间隔(ms)': diff,
                    })

            abnormal_time_length = sum(diff for diff in time_diffs if diff > threshold) if time_diffs else 0
            abnormal_lines = len(abnormal_records)
            effective_time_length = (total_time_length - abnormal_time_length) / 1000  # s
            effective_lines = all_lines - abnormal_lines

            # 计算帧率，避免除零错误
            fps = effective_lines / effective_time_length if effective_time_length > 0 else 0

            # 返回分析结果，格式化时间为 "月-日 时:分:秒.毫秒"
            summary_result = {
                '文件名': os.path.basename(log_file_path),
                '开始时间点': start_time.strftime("%m-%d %H:%M:%S.%f")[:-3],
                '结束时间点': end_time.strftime("%m-%d %H:%M:%S.%f")[:-3],
                '实际总时间长度(ms)': total_time_length,
                '实际总行数': all_lines,
                '异常时间总长度(ms)': abnormal_time_length,
                '异常行数': abnormal_lines,
                '有效总时间(s)': effective_time_length,
                '有效总行数': effective_lines,
                '服务-推理帧率(fps)': fps,
            }

            return summary_result, abnormal_records
    except Exception as e:
        print(f"分析FPS_service文件 {log_file_path} 时发生错误: {e}")
        return None, None


def analyze_fps_sdk_log(log_file_path):
    """分析FPS_sdk类型的日志文件并返回分析结果"""
    time_pattern = re.compile(r' (\d+\.\d+)ms"$')
    total_time_ms = 0.0
    line_count = 0

    try:
        with open(log_file_path, 'r', encoding='utf-8') as file:
            for line in file:
                line_count += 1
                match = time_pattern.search(line)
                if match:
                    time_str = match.group(1)
                    total_time_ms += float(time_str)

        total_time_s = total_time_ms / 1000.0

        if total_time_s > 0:
            lines_per_second = line_count / total_time_s
        else:
            lines_per_second = 0.0

        return {
            '文件名': os.path.basename(log_file_path),
            '总行数': line_count,
            '总耗时(ms)': total_time_ms,
            '总耗时(s)': total_time_s,
            '总行数/总耗时(行/秒)': lines_per_second
        }

    except Exception as e:
        print(f"分析FPS_sdk文件 {log_file_path} 时发生错误: {e}")
        return None


def main():
    # 请修改为你的日志文件所在目录路径
    logs_directory = r"D:\dms3_project\性能测试\日志获取\V0.0.3性能工具\cpu_log"

    # 输出Excel文件路径
    output_excel_file = os.path.join(logs_directory, "fps_all.xlsx")

    try:
        # 获取目录下所有符合条件的日志文件
        fps_service_files = [
            os.path.join(logs_directory, f)
            for f in os.listdir(logs_directory)
            if f.lower().find("fps_service") != -1 and f.lower().endswith(".log")
        ]

        fps_sdk_files = [
            os.path.join(logs_directory, f)
            for f in os.listdir(logs_directory)
            if f.lower().find("fps_sdk") != -1 and f.lower().endswith(".log")
        ]

        print(f"找到 {len(fps_service_files)} 个FPS_service日志文件，开始分析...")
        print(f"找到 {len(fps_sdk_files)} 个FPS_sdk日志文件，开始分析...")

        # 分析FPS_service日志文件
        fps_service_summary = []
        fps_service_abnormals = []

        for log_file in fps_service_files:
            print(f"\n分析FPS_service文件: {log_file}")
            summary, abnormals = analyze_fps_service_log(log_file)
            if summary:
                fps_service_summary.append(summary)
            if abnormals:
                fps_service_abnormals.extend(abnormals)

        # 分析FPS_sdk日志文件
        fps_sdk_results = []

        for log_file in fps_sdk_files:
            print(f"\n分析FPS_sdk文件: {log_file}")
            result = analyze_fps_sdk_log(log_file)
            if result:
                fps_sdk_results.append(result)

        # 写入Excel文件
        if fps_service_summary or fps_sdk_results:
            with pd.ExcelWriter(output_excel_file, engine='openpyxl') as writer:
                # 写入FPS_service汇总表
                if fps_service_summary:
                    service_df = pd.DataFrame(fps_service_summary)
                    service_df.to_excel(writer, sheet_name='fps_service', index=False)

                    # 写入FPS_service异常记录表
                    if fps_service_abnormals:
                        abnormal_df = pd.DataFrame(fps_service_abnormals)
                        cols = ['异常时间点', '间隔(ms)'] + [col for col in abnormal_df.columns if
                                                             col not in ['异常时间点', '间隔(ms)']]
                        abnormal_df = abnormal_df[cols]
                        abnormal_df.to_excel(writer, sheet_name='fps_service异常点记录', index=False)

                # 写入FPS_sdk分析结果
                if fps_sdk_results:
                    sdk_df = pd.DataFrame(fps_sdk_results)
                    # 调整列顺序
                    if '文件名' in sdk_df.columns and '总行数' in sdk_df.columns:
                        cols = ['文件名', '总行数', '总耗时(ms)', '总耗时(s)', '总行数/总耗时(行/秒)']
                        sdk_df = sdk_df[cols]
                    sdk_df.to_excel(writer, sheet_name='fps_sdk分析结果', index=False)

            print(f"\n分析结果已保存到: {output_excel_file}")

            # 打印汇总信息
            print("\n===== 分析汇总 =====")
            print(f"FPS_service文件分析数: {len(fps_service_summary)}")
            print(f"FPS_sdk文件分析数: {len(fps_sdk_results)}")
        else:
            print("没有生成有效的分析结果")

    except Exception as e:
        print(f"执行过程中发生错误: {e}")


if __name__ == "__main__":
    main()