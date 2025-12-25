import os


def filter_log(input_file, output_file=None, target_string="/bin/mach_per"):
    """
    过滤日志文件，仅保留包含指定字符串的行

    参数:
    input_file (str): 输入日志文件路径
    output_file (str, optional): 输出文件路径，默认为None(在原文件名后添加_filtered)
    target_string (str, optional): 要筛选的目标字符串，默认为"/mnt/bin/mach"
    """
    try:
        # 检查输入文件是否存在
        if not os.path.exists(input_file):
            print(f"错误: 文件 '{input_file}' 不存在")
            return False

        # 如果未指定输出文件，生成默认输出文件名
        if output_file is None:
            file_name, file_ext = os.path.splitext(input_file)
            output_file = f"{file_name}_filtered{file_ext}"

        # 读取文件并过滤内容
        with open(input_file, 'r', encoding='utf-8') as f_in:
            lines = f_in.readlines()

        # 过滤包含目标字符串的行
        filtered_lines = [line for line in lines if target_string in line]

        # 写入过滤后的内容到输出文件
        with open(output_file, 'w', encoding='utf-8') as f_out:
            f_out.writelines(filtered_lines)

        print(f"过滤完成! 共处理 {len(lines)} 行，保留 {len(filtered_lines)} 行")
        print(f"结果已保存至: {output_file}")
        return True

    except Exception as e:
        print(f"处理文件时发生错误: {e}")
        return False


if __name__ == "__main__":
    # 直接在代码中指定目标文件路径
    input_file = r"D:\DMS2-项目\V0.0.3性能工具\cpu_log\mach_QNX_CPU_20250319231609.log"

    # 调用过滤函数
    filter_log(input_file)