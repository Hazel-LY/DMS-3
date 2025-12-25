import os


def filter_log_file():
    """
    从指定日志文件中筛选包含特定关键字的行

    返回:
    str: 输出文件路径
    """
    # 定义输入文件路径
    input_file = r"D:\DMS3-项目\性能测试\日志获取\V0.0.2性能工具\cpu_log\FPS_service_20250528194732.log"

    # 确保文件存在
    if not os.path.exists(input_file):
        print(f"错误：找不到文件 '{input_file}'")
        return None

    # 定义要筛选的关键字
    keyword = 'send data SendDataToAndroidImpl'

    # 构建输出文件路径（在同一目录下）
    base_name, ext = os.path.splitext(input_file)
    output_file = f"{base_name}_filtered{ext}"

    # 读取文件并筛选包含关键字的行
    filtered_lines = []
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            for line in f:
                if keyword in line:
                    filtered_lines.append(line)
    except Exception as e:
        print(f"错误：读取文件时发生异常: {e}")
        return None

    # 将筛选结果写入新文件
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.writelines(filtered_lines)
        print(f"已成功筛选 {len(filtered_lines)} 行，保存到 '{output_file}'")
        return output_file
    except Exception as e:
        print(f"错误：写入文件时发生异常: {e}")
        return None


if __name__ == "__main__":
    filter_log_file()