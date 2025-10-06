import cv2  # opencv读取的格式是BGR
import matplotlib.pyplot as plt
import numpy as np
import serial
import tkinter as tk
from tkinter import messagebox, ttk, font
from PIL import Image, ImageTk
import threading
import time, csv, os
from datetime import datetime
import data_processing.sheet_processing as dp  # 假设该模块存在
import shutil, tempfile

# 全局变量
video_source = 0  # 默认使用第一个可用摄像头
threshold = 32
is_preview_running = False
preview_thread = None
vc = None
mid_x, mid_y = 0, 0  # 帧的中点坐标

# 检测系统中可用的摄像头
def detect_cameras():
    """检测系统中可用的摄像头，返回可用摄像头索引和名称的列表"""
    available_cameras = []
    # 尝试检测前10个可能的摄像头（通常系统不会有这么多）
    for i in range(10):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            # 对于摄像头名称，OpenCV没有直接获取的方法，这里使用通用命名方式
            # 在实际应用中，可以根据系统类型使用特定API获取真实名称
            available_cameras.append((i, f"摄像头 {i}"))
            cap.release()
    return available_cameras

# 创建主窗口
root = tk.Tk()
root.title("牛顿环实验系统")

# 获取屏幕尺寸并设置窗口为最大化
screen_width = root.winfo_screenwidth()
screen_height = root.winfo_screenheight()
root.geometry(f"{screen_width}x{screen_height}+0+0")
root.state("zoomed")

# ========== 全局字体设置 ==========
# 设置Tk原生组件默认字体
default_font = font.nametofont("TkDefaultFont")
default_font.configure(family="SimHei", size=24)
root.option_add("*Font", default_font)  # 应用到所有组件

# 设置文本相关组件字体
text_font = font.nametofont("TkTextFont")
text_font.configure(family="SimHei", size=24)

# 设置ttk组件样式
style = ttk.Style()
style.configure(".", font=("SimHei", 24))  # 所有ttk组件默认样式

# 调整Treeview样式（适配大字体）
style.configure("Treeview.Heading", font=("SimHei", 24, "bold"))  # 表头加粗
style.configure("Treeview", rowheight=50)  # 增加行高适应字体

# 滑块专用字体
scale_font = font.Font(family="SimHei", size=24)

# ========== 顶部区域：摄像头选择、功能按钮 ==========
top_frame = tk.Frame(root)
top_frame.pack(fill=tk.X, padx=20, pady=15)

# 启动预览按钮
start_preview_btn = tk.Button(top_frame, text="启动预览", padx=10, pady=5)
start_preview_btn.pack(side=tk.LEFT, padx=15)

# 摄像头选择：标签 + 下拉框
cam_label = tk.Label(top_frame, text="请选择摄像头：")
cam_label.pack(side=tk.LEFT, padx=15)

# 检测可用摄像头并设置下拉框
available_cameras = detect_cameras()
if not available_cameras:
    # 如果没有检测到摄像头，显示警告并添加一个默认选项
    messagebox.showwarning("警告", "未检测到可用摄像头")
    cam_combobox = ttk.Combobox(top_frame, values=["0 (未检测到摄像头)"], width=20)
    cam_combobox.current(0)
else:
    # 使用检测到的摄像头填充下拉框
    cam_values = [f"{idx} - {name}" for idx, name in available_cameras]
    cam_combobox = ttk.Combobox(top_frame, values=cam_values, width=20)
    cam_combobox.current(0)  # 默认选中第一个摄像头
    video_source = available_cameras[0][0]  # 设置默认摄像头索引

cam_combobox.pack(side=tk.LEFT, padx=15)

# 开始/停止计数按钮
count_btn = tk.Button(top_frame, text="开始/停止计数", padx=10, pady=5)
count_btn.pack(side=tk.LEFT, padx=15)

# 一键导出CSV按钮
export_btn = tk.Button(top_frame, text="一键导出CSV", padx=10, pady=5)
export_btn.pack(side=tk.LEFT, padx=15)


# ========== 操作说明标签 ==========
instruct_label = tk.Label(
    root,
    text="操作：①选摄像头→②启动预览→③计数→④导出数据",
    font=("SimHei", 24)
)
instruct_label.pack(fill=tk.X, padx=20, pady=15)


# ========== 中间区域：参数输入 + 马达控制 ==========
middle_frame = tk.Frame(root)
middle_frame.pack(fill=tk.BOTH, padx=20, pady=15)

# 左半部分：参数输入（标签 + 输入框）
left_middle_frame = tk.Frame(middle_frame)
left_middle_frame.pack(side=tk.LEFT, fill=tk.Y, padx=20)

# 条纹计数
strip_count_label = tk.Label(left_middle_frame, text="条纹计数：")
strip_count_label.grid(row=0, column=0, sticky=tk.W, padx=15, pady=15)
strip_count_entry = tk.Entry(left_middle_frame, width=15, font=("SimHei", 24))
strip_count_entry.grid(row=0, column=1, padx=15, pady=15)

# 暗纹圈数
dark_ring_label = tk.Label(left_middle_frame, text="暗纹圈数：")
dark_ring_label.grid(row=1, column=0, sticky=tk.W, padx=15, pady=15)
dark_ring_entry = tk.Entry(left_middle_frame, width=15, font=("SimHei", 24))
dark_ring_entry.grid(row=1, column=1, padx=15, pady=15)

# 计时（秒）
time_label = tk.Label(left_middle_frame, text="计时（秒）：")
time_label.grid(row=2, column=0, sticky=tk.W, padx=15, pady=15)
time_entry = tk.Entry(left_middle_frame, width=15, font=("SimHei", 24))
time_entry.insert(0, "0.00")  # 默认值
time_entry.grid(row=2, column=1, padx=15, pady=15)

# 比例尺
scale_label = tk.Label(left_middle_frame, text="比例尺：")
scale_label.grid(row=3, column=0, sticky=tk.W, padx=15, pady=15)
scale_entry = tk.Entry(left_middle_frame, width=15, font=("SimHei", 24))
scale_entry.insert(0, "0.005")  # 默认值
scale_entry.grid(row=3, column=1, padx=15, pady=15)

# 梯度阈值
brightness_label = tk.Label(left_middle_frame, text="梯度阈值：")
brightness_label.grid(row=4, column=0, sticky=tk.W, padx=15, pady=15)
brightness_entry = tk.Entry(left_middle_frame, width=15, font=("SimHei", 24))
brightness_entry.insert(0, str(threshold))  # 初始值设置为threshold
brightness_entry.grid(row=4, column=1, padx=15, pady=15)

# 右半部分：马达控制按钮
right_middle_frame = tk.Frame(middle_frame)
right_middle_frame.pack(side=tk.LEFT, fill=tk.Y, padx=50)

start_motor_btn = tk.Button(right_middle_frame, text="启动马达", width=15, height=2)
start_motor_btn.pack(pady=20)

stop_motor_btn = tk.Button(right_middle_frame, text="停止马达", width=15, height=2)
stop_motor_btn.pack(pady=20)


# ========== 滑块区域：比例尺 + 亮度阈值调节 ==========
scale_frame = tk.Frame(root)
scale_frame.pack(fill=tk.X, padx=20, pady=15)

# 比例尺滑块（范围0.0~0.010，步长0.001）
scale_scale = tk.Scale(
    scale_frame,
    from_=0.0,
    to=0.01,
    resolution=0.001,
    orient=tk.HORIZONTAL,
    length=600,
    font=scale_font,
    tickinterval=0.002  # 刻度间隔
)
scale_scale.set(0.005)  # 默认值
scale_scale.pack(side=tk.LEFT, padx=30)

# 亮度阈值滑块（范围0~255）
brightness_scale = tk.Scale(
    scale_frame,
    from_=0,
    to=255,
    orient=tk.HORIZONTAL,
    length=600,
    font=scale_font,
    tickinterval=50  # 刻度间隔
)
brightness_scale.set(threshold)  # 初始值设置为threshold
brightness_scale.pack(side=tk.LEFT, padx=30)


# ========== 底部区域：暗纹数据表格 ==========
bottom_frame = tk.Frame(root)
bottom_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

# 表格标题标签
table_label = tk.Label(bottom_frame, text="暗纹序号和直径", font=("SimHei", 24, "bold"))
table_label.pack(anchor=tk.W, pady=15)

# 表格（用ttk.Treeview实现列显示）
columns = ("暗纹序号", "参考距离/cm", "流经时间t/s")
tree = ttk.Treeview(bottom_frame, columns=columns, show="headings")
for col in columns:
    tree.heading(col, text=col)  # 列标题
    tree.column(col, width=300, anchor=tk.CENTER)  # 加宽列宽适应字体
tree.pack(fill=tk.BOTH, expand=True)


# 视频预览函数
def preview_video():
    global vc, mid_x, mid_y, is_preview_running, threshold
    
    # 获取选中的摄像头
    selected_cam = video_source  # 使用全局变量中存储的摄像头索引
    vc = cv2.VideoCapture(selected_cam)
    
    # 检查是否打开正确
    if not vc.isOpened():
        messagebox.showerror("错误", "无法打开摄像头，请检查选择的摄像头是否正确")
        is_preview_running = False
        start_preview_btn.config(text="启动预览")
        return
    
    # 获取第一帧并计算中点
    ret, frame = vc.read()
    if ret:
        height, width = frame.shape[:2]
        mid_x, mid_y = width // 2, height // 2
        print(f"帧的中点坐标为: ({mid_x}, {mid_y})")
    
    # 【关键修改点】摄像头画面处理
    # 预览循环
    while is_preview_running and vc.isOpened():
        ret, frame = vc.read()
        if frame is None:
            break
        if ret:
            # 显示原图
            cv2.imshow('raw', frame)
            
            # 显示中间区域
            cat = frame[mid_y-180:mid_y+180, mid_x-180:mid_x+180]
            cv2.imshow('cut', cat)
            
            # 图像处理
            gray = cv2.cvtColor(cat, cv2.COLOR_BGR2GRAY)
            sobelx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
            
            # 取绝对值并转换为8位整数
            sobelx_abs = np.absolute(sobelx)
            sobelx_scaled = np.uint8(255 * sobelx_abs / np.max(sobelx_abs))
            
            # 二值化处理
            ret, binary = cv2.threshold(sobelx_scaled, threshold, 255, cv2.THRESH_BINARY)
            cv2.imshow('pcd', binary)
        
        # 每100ms检查一次，同时响应按键
        if cv2.waitKey(100) & 0xFF == 27:  # Esc键退出
            stop_preview()
            break
    
    # 清理资源
    vc.release()
    cv2.destroyAllWindows()


# 启动/停止预览
def toggle_preview():
    global is_preview_running, preview_thread
    
    if not is_preview_running:
        # 启动预览
        is_preview_running = True
        start_preview_btn.config(text="停止预览")
        preview_thread = threading.Thread(target=preview_video, daemon=True)
        preview_thread.start()
    else:
        # 停止预览
        stop_preview()


# 停止预览
def stop_preview():
    global is_preview_running
    is_preview_running = False
    start_preview_btn.config(text="启动预览")
    if vc is not None:
        vc.release()
    cv2.destroyAllWindows()


# 更新阈值
def update_threshold(value):
    global threshold
    threshold = int(value)
    brightness_entry.delete(0, tk.END)
    brightness_entry.insert(0, str(threshold))


# 绑定摄像头选择变化
def on_cam_change(event):
    global video_source
    # 从选择的文本中提取摄像头索引
    selected_text = cam_combobox.get()
    try:
        # 提取数字部分作为摄像头索引
        video_source = int(selected_text.split()[0])
        # 如果预览正在运行，重启预览以切换摄像头
        if is_preview_running:
            stop_preview()
            # 短暂延迟后启动新的预览
            root.after(500, toggle_preview)
    except (ValueError, IndexError):
        messagebox.showerror("错误", "无法解析摄像头选择")


# 绑定亮度输入框变化
def on_brightness_entry_change(event):
    try:
        value = int(brightness_entry.get())
        if 0 <= value <= 255:
            brightness_scale.set(value)
            global threshold
            threshold = value
    except ValueError:
        pass


# 绑定按钮和事件
start_preview_btn.config(command=toggle_preview)
cam_combobox.bind("<<ComboboxSelected>>", on_cam_change)
brightness_scale.config(command=update_threshold)
brightness_entry.bind("<FocusOut>", on_brightness_entry_change)
brightness_entry.bind("<Return>", on_brightness_entry_change)

# 按Esc键退出程序
root.bind("<Escape>", lambda event: root.destroy())

# 启动主循环
root.mainloop()
