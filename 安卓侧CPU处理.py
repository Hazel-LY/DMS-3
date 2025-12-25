import re
import pandas as pd
import logging
from typing import List

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def process_cpu_log(input_file: str, output_file: str) -> None:
    """
    处理CPU日志文件，提取特定进程信息并保存为Excel，包含%CPU的统计信息

    Args:
        input_file: 输入日志文件路径
        output_file: 输出Excel文件路径
    """
    # 定义要提取的字段表头
    headers = [
        'PID', 'USER', 'PR', 'NI', 'VIRT', 'RES', 'SHR',
        '%CPU', '%MEM', 'TIME+', 'COMMAND'
    ]

    # 存储提取的数据
    data: List[List[str]] = []

    # 正则表达式模式，用于匹配日志行并提取字段
    pattern = r'\s*(\d+)\s+(\w+)\s+(\d+)\s+(-?\d+)\s+(\d+\w)\s+(\d+\w)\s+(\d+\w)\s+[A-Z]\s+(\d+\.?\d*)\s+(\d+\.?\d*)\s+(\d+:\d+\.\d+)\s+(com\.mach\.lionDMS)\s*'

    try:
        # 读取并处理日志文件
        with open(input_file, 'r', encoding='utf-8', errors='ignore') as f:
            logger.info(f"开始处理日志文件: {input_file}")
            line_count = 0
            matched_count = 0

            for line in f:
                line_count += 1
                # 仅处理包含com.mach.lionDMS的行
                if 'com.mach.lionDMS' in line:
                    # 清除可能的ANSI转义字符
                    cleaned_line = re.sub(r'\x1B\[[0-?]*[ -/]*[@-~]', '', line)

                    # 尝试匹配模式
                    match = re.match(pattern, cleaned_line)
                    if match:
                        matched_count += 1
                        # 提取匹配的字段
                        row = [
                            match.group(1),  # PID
                            match.group(2),  # USER
                            match.group(3),  # PR
                            match.group(4),  # NI
                            match.group(5),  # VIRT
                            match.group(6),  # RES
                            match.group(7),  # SHR
                            match.group(8),  # %CPU
                            match.group(9),  # %MEM
                            match.group(10),  # TIME+
                            match.group(11)  # COMMAND
                        ]
                        data.append(row)
                    else:
                        # 记录匹配失败的行，便于调试
                        logger.debug(f"行 {line_count} 匹配失败: {cleaned_line.strip()}")

            logger.info(f"日志处理完成，共读取 {line_count} 行，匹配 {matched_count} 行")

            # 创建DataFrame
            df = pd.DataFrame(data, columns=headers)

            # 转换%CPU列为数值类型
            try:
                df['%CPU'] = pd.to_numeric(df['%CPU'])
            except ValueError:
                logger.warning("%CPU列无法完全转换为数值类型，统计结果可能不准确")

            # 计算每个COMMAND的%CPU平均值、峰值和谷值
            cpu_stats = df.groupby('COMMAND')['%CPU'].agg(
                平均值='mean',
                峰值='max',
                谷值='min'
            ).reset_index()

            # 将统计信息合并回原始DataFrame
            df = pd.merge(df, cpu_stats, on='COMMAND', how='left')

            # 调整列的顺序，将统计信息放在COMMAND后面
            cols = df.columns.tolist()
            # 找到COMMAND列的位置
            command_index = cols.index('COMMAND')
            # 重新排列列，将平均值、峰值、谷值放在COMMAND后面
            new_cols = cols[:command_index + 1] + ['平均值', '峰值', '谷值'] + cols[command_index + 1:-3]
            df = df[new_cols]

            # 保存为Excel
            df.to_excel(output_file, index=False)
            logger.info(f"已成功将数据保存到 {output_file}，共处理 {len(data)} 行记录")

    except FileNotFoundError:
        logger.error(f"错误: 找不到输入文件 {input_file}")
        raise
    except Exception as e:
        logger.error(f"处理日志时发生错误: {str(e)}")
        raise


if __name__ == "__main__":
    # 输入文件路径和输出文件路径
    input_log = r"E:\环境准备\0901-台架发版验证-V0.20.0\V0.0.3性能工具\cpu.log"
    output_excel = r"E:\环境准备\0901-台架发版验证-V0.20.0\V0.0.3性能工具\cpu_analysis.xlsx"

    # 处理日志并生成Excel
    process_cpu_log(input_log, output_excel)
