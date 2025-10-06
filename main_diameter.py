# 导入必要的库
import cv2  # 用于摄像头摄像头图像采集、处理（如灰度转换、绘制图形等）
import numpy as np  # 提供数值计算支持（本代码暂未直接使用，预留扩展）
import tkinter as tk  # 构建图形用户界面（GUI）的基础库
from tkinter import messagebox, ttk  # messagebox用于弹出提示框；ttk提供更美观的界面控件
from PIL import Image, ImageTk  # PIL库用于图像格式转换（将OpenCV的图像格式转为Tkinter可显示格式）
import threading  # 用于创建多线程，实现摄像头预览与界面交互的并行处理（避免界面卡顿）
import time  # 用于控制帧率、计时功能（记录计数时长）
import csv  # 新增：用于CSV文件操作
import os  # 新增：用于文件路径处理
from datetime import datetime  # 新增：用于获取当前时间
import serial
import data_processing.sheet_processing as dp
import shutil, tempfile

# -i https://pypi.tuna.tsinghua.edu.cn/simple

global whether_first         # 这个是用来避免第一次亮度变化被记录用的代码，请勿修改
# global bright_delta_t        # 上一个亮条纹持续时间
global ct_count         # 最关键的暗条纹
bright_delta_t = 114514
whether_first = 2
ct_count = -64
# global rct_brt_dtt
# rct_brt_dtt = 0
global csv_name
csv_name = "May the force be with you.csv"
dark_delta_t_vector = []

class NewtonRingExperiment(tk.Tk):
    """
    牛顿环实验系统（实时更新计数）
    核心功能：
    1. 通过摄像头采集牛顿环干涉图像
    2. 支持手动控制十字叉丝定位（鼠标拖动或WASD键盘控制）
    3. 实时检测叉丝位置的条纹明暗变化并计数
    4. 自动计算暗纹圈数（基于条纹变化次数）
    5. 记录计数过程的时间并实时显示
    6. 所有计数结果不可手动修改，确保实验数据准确性
    7. 新增：支持将列表数据导出为CSV文件到桌面，解决表头乱码问题
    
    核心特性：条纹计数和暗纹圈数随检测结果实时动态更新，且输入框设为只读
    """
    
    # 寻找列表中最大值（除了第1个数）的索引值
    def crutial_count( self , dark_delta_t_vector ):
        output = 0
        for k in range ( 0 , len( dark_delta_t_vector ) , 1 ):
            if dark_delta_t_vector[output] < dark_delta_t_vector[k]:
                output = k
        # print(output)
        return output

    # 定义变量，初始化
    def __init__(self):
        # 调用父类tk.Tk的初始化方法，创建主窗口
        super().__init__()  
        # 设置窗口标题字体为24
        self.option_add("*Font", ("SimHei", 24))
        # 设置窗口标题
        self.title("牛顿环实验系统（手动叉丝+实时计数）")  

        # 添加按钮样式定义（用于设置所有按钮字体大小为24）
        self.style = ttk.Style()
        self.style.configure("LargeButton.TButton", font=("SimHei", 24))
        # 新增：设置列表表头和内容字体为20
        self.style.configure("Treeview.Heading", font=("SimHei", 20))
        self.style.configure("Treeview", font=("SimHei", 20), rowheight=35)

        # 调用界面初始化方法，创建所有交互控件
        self.init_ui()  
        # 创建阈值分割窗口
        self.create_threshold_window()
        # 创建摄像头预览窗口
        self.create_camera_window()
        # 设置阈值窗口字体
        self.threshold_window.option_add("*Font", ("SimHei", 24))
        # 设置摄像头预览窗口字体
        self.camera_window.option_add("*Font", ("SimHei", 24))

        # -------------------------- 核心变量定义 --------------------------
        # 新增：比例尺变量（默认值1，范围0.005-10）
        self.scale_ratio = 0.005  # 比例尺默认值
        # 新增：亮度阈值变量（默认55，范围0-255）
        self.brightness_threshold = 55 # 亮度阈值默认值
        
        # 摄像头相关变量
        self.camera_running = False  # 摄像头运行状态标志（False：未运行；True：运行中）
        self.frame = None  # 缓存当前摄像头采集的一帧图像（用于后续处理和显示）
        self.camera_indices = self.list_cameras()  # 调用方法获取所有可用摄像头索引列表
        self.selected_cam = 0  # 默认选中的摄像头索引（初始为第1个可用摄像头）

        # 十字叉丝控制变量（用于定位检测点）
        self.cross_x = None  # 十字叉丝中心X坐标（像素单位，初始为None，首次显示时自动设为图像中心）
        self.cross_y = None  # 十字叉丝中心Y坐标（像素单位）
        self.dragging = False  # 鼠标拖动叉丝的状态标志（False：未拖动；True：拖动中）
        self.drag_start_x = 0  # 鼠标开始拖动时的X坐标（用于计算拖动偏移量）
        self.drag_start_y = 0  # 鼠标开始拖动时的Y坐标（用于计算拖动偏移量）
        self.move_step = 1  # 键盘WASD控制叉丝移动的步长（像素单位，每次按键移动1像素）

        # 条纹计数控制变量（检测明暗变化）
        self.counting = False  # 计数功能的启停标志（False：停止；True：开始）
        self.stripe_counter = 0  # 条纹变化计数器（记录明暗交替的总次数，初始为0）
        self.last_brightness = None  # 上一帧中叉丝位置的亮度状态（True：亮；False：暗；None：未初始化）

        # 计时功能变量（记录计数过程的时长）
        self.timer_running = False  # 计时器运行状态标志（False：停止；True：运行中）
        self.start_time = 0  # 计数开始时的时间戳（用于计算已流逝时间）
        self.elapsed_time = 0.0  # 计数过程中已流逝的时间（单位：秒，保留3位小数）

    # 创建阈值分割窗口
    def create_threshold_window(self):
        self.threshold_window = tk.Toplevel(self)
        self.threshold_window.title("阈值分割图像")
        self.threshold_label = ttk.Label(self.threshold_window)
        self.threshold_label.pack(padx=10, pady=10)

    # 创建摄像头预览窗口
    def create_camera_window(self):
        self.camera_window = tk.Toplevel(self)
        self.camera_window.title("摄像头预览")
        self.lbl_view = ttk.Label(self.camera_window)
        self.lbl_view.pack(padx=10, pady=10)
        # 绑定摄像头窗口的鼠标事件
        self.camera_window.bind("<Button-1>", self.on_mouse_press)
        self.camera_window.bind("<B1-Motion>", self.on_mouse_drag)
        self.camera_window.bind("<ButtonRelease-1>", self.on_mouse_release)
        # 绑定键盘事件到摄像头窗口
        self.camera_window.bind("<KeyPress>", self.on_key_press)

    # 【重要修改点】列表追加内容函数
    def add_to_list(self, value1, value2, value3):
        """
        向列表中添加一行数据
        参数：三个值分别对应列表的三列
        """
        # 在列表末尾插入新行，值分别对应三列
        self.new_list.insert("", "end", values=(value1, value2, value3))
        # 获取所有列表项，取最后一项并滚动到该位置
        items = self.new_list.get_children()
        if items:  # 确保列表不为空
            self.new_list.see(items[-1])  # 滚动到最后一项

    # 【重要修改点】CSV导出功能（解决表头乱码）
    def export_to_csv(self):
        """
        将列表数据导出为CSV文件至桌面
        文件名格式：当前时间（YYYYMMDD_HHMMSS.csv）
        解决乱码方案：使用utf-8-sig编码（兼容Windows系统中文显示）
        """

        global ct_count
        ct_count = self.crutial_count(dark_delta_t_vector)
        # print(ct_count)
        # 检查列表是否有数据
        items = self.new_list.get_children()
        if not items:
            messagebox.showwarning("提示", "列表为空，没有可导出的数据！")
            return

        try:
            # 获取桌面路径（兼容Windows和macOS）
            desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
            
            # 生成当前时间文件名（格式：YYYYMMDD_HHMMSS.csv）
            current_time = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{current_time}.csv"
            csv_path = os.path.join(desktop_path, filename)

            # 写入CSV文件（使用utf-8-sig编码解决表头乱码）
            with open(csv_path, mode='w', newline='', encoding='utf-8-sig') as file:
                writer = csv.writer(file)
                
                # 写入表头（从列表标题获取）
                headers = [self.new_list.heading(col)['text'] for col in self.new_list['columns']]
                writer.writerow(headers)
                
                # 写入数据行
                for item in items:
                    row_data = self.new_list.item(item)['values']
                    writer.writerow(row_data)
                
                # # 在原程序的export_to_csv方法中，将表头行改为：
                #     headers = ["Number", "Diameter/cm", "Time/s"]  # 直接替换原表头
                #     writer.writerow(headers)
            
            # 确定复制源与目的地
            xlsx_name = "diameter_result.xlsx"
            xlsx_src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),"data_processing" , xlsx_name)
            xlsx_dst_path = os.path.join(os.path.join(os.path.expanduser("~"), "Desktop"), xlsx_name)

            # 删除桌面文件夹里的东西
            if os.path.exists(xlsx_dst_path):
                os.remove(xlsx_dst_path)
                # print(f"文件 {xlsx_dst_path} 已成功删除")
            else:
                # print(f"文件 {xlsx_dst_path} 不存在")
                pass

            # 复制到桌面
            shutil.copy(xlsx_src_path,xlsx_dst_path)
            xlsx_path = xlsx_dst_path

            # 开始填充数据
            try:

                # 检测数据量是否充足
                zero_line = ct_count + 1
                s = dp.read_csv(zero_line + 30 , 2 , csv_path)
                s = dp.read_csv(zero_line - 30, 2 , csv_path)
                del s

            except:
                messagebox.showerror("Error!","错误！数据过少，请确保暗条纹数量不小于30.")

            # 在CSV里编辑序号
            dp.edit_csv( zero_line , 1 , csv_path , 0 )
            total_line_amount = len(dark_delta_t_vector) + 1

            # 下【OK】
            for k in range( 1 , total_line_amount - zero_line + 1 , 1 ):
                dp.edit_csv( zero_line + k , 1 , csv_path , k)
            
            # 上【OK】
            # upper_limit = ct_count - 1
            for k in range( 1 , ct_count , 1 ):
                dp.edit_csv( zero_line - k , 1 , csv_path , -k )

            for k in range(15):

                number_m = 21 + k
                number_n = 6 + k
                
                L_m = dp.read_csv( zero_line - number_m , 2 , csv_path ) * 10
                R_m = dp.read_csv( zero_line + number_m , 2 , csv_path ) * 10

                L_n = dp.read_csv( zero_line - number_n , 2 , csv_path ) * 10
                R_n = dp.read_csv( zero_line + number_n , 2 , csv_path ) * 10

                dp.edit_xlsx( 2 + k , 1 , xlsx_dst_path , number_m )
                dp.edit_xlsx( 2 + k , 5 , xlsx_dst_path , number_n )

                dp.edit_xlsx( 2 + k , 2 , xlsx_dst_path , L_m)
                dp.edit_xlsx( 2 + k , 3 , xlsx_dst_path , R_m)

                dp.edit_xlsx( 2 + k , 6 , xlsx_dst_path , L_n)
                dp.edit_xlsx( 2 + k , 7 , xlsx_dst_path , R_n)

            # for k in range(5):

            #     number_m = 26 + k
            #     number_n = 21 + k
                
            #     L_m = dp.read_csv( zero_line - number_m , 2 , csv_path ) * 10
            #     R_m = dp.read_csv( zero_line + number_m , 2 , csv_path ) * 10

            #     L_n = dp.read_csv( zero_line - number_n , 2 , csv_path ) * 10
            #     R_n = dp.read_csv( zero_line + number_n , 2 , csv_path ) * 10

            #     dp.edit_xlsx( 2 + k , 1 , xlsx_dst_path , number_m )
            #     dp.edit_xlsx( 2 + k , 5 , xlsx_dst_path , number_n )

            #     dp.edit_xlsx( 2 + k , 2 , xlsx_dst_path , L_m)
            #     dp.edit_xlsx( 2 + k , 3 , xlsx_dst_path , R_m)

            #     dp.edit_xlsx( 2 + k , 6 , xlsx_dst_path , L_n)
            #     dp.edit_xlsx( 2 + k , 7 , xlsx_dst_path , R_n)

            messagebox.showinfo("成功", f"数据已导出到桌面：\n{filename}")
        
        except Exception as e:
            messagebox.showerror("导出失败", f"导出过程出错：\n{str(e)}")

    # 启动马达    
    def RunMotor(self):
        """启动马达的方法"""
        arduino = serial.Serial("COM3", 9600)
        time.sleep(1)
        arduino.write(b'1')
        arduino.close()
        # 可在此处添加启动马达的具体逻辑
        # print("已试图向Arduino板子发送命令1")
    
    # 停止马达
    def StopMotor(self):
        """停止马达的方法"""
        arduino = serial.Serial("COM3", 9600)
        time.sleep(1)
        arduino.write(b'0')
        arduino.close()
        # 可在此处添加停止马达的具体逻辑
        # print("已试图向Arduino板子发送命令0")
    
    # 初始化图形用户界面
    def init_ui(self):
        """
        初始化图形用户界面：
        1. 创建所有交互控件（按钮、输入框、列表、图像显示区等）
        2. 通过网格布局（grid）排列控件，设置位置和间距
        3. 将条纹计数、暗纹圈数、计时等输入框设为只读，防止手动修改
        4. 绑定鼠标和键盘事件，实现交互功能
        5. 新增：添加CSV导出按钮
        """
        # -------------------------- 第一行：摄像头控制区 --------------------------
        # 启动预览按钮：点击后调用start_camera方法启动摄像头
        self.btn_start_cam = ttk.Button(self, text="启动预览", command=self.start_camera, style="LargeButton.TButton")
        # 放置在第0行第0列，设置内外边距（padx：水平间距；pady：垂直间距）
        self.btn_start_cam.grid(row=0, column=0, padx=5, pady=5)  

        # 摄像头选择提示标签：提示用户选择摄像头
        self.lbl_cam_select = ttk.Label(self, text="请选择摄像头：")
        # 放置在第0行第1列，右对齐（sticky="e"），与下拉框对齐
        self.lbl_cam_select.grid(row=0, column=1, padx=5, pady=5, sticky="e")  

        # 摄像头选择下拉框：用于选择可用摄像头，状态设为只读（防止手动输入）
        self.cam_var = tk.StringVar()  # 绑定下拉框的选中值（StringVar为Tkinter的字符串变量）
        self.cb_cam = ttk.Combobox(self, textvariable=self.cam_var, state="readonly")
        # 放置在第0行第2列
        self.cb_cam.grid(row=0, column=2, padx=5, pady=5)  

        # 计数启停按钮：点击后调用toggle_counting方法切换计数状态，应用LargeButton样式
        self.btn_count = ttk.Button(self, text="开始/停止计数", command=self.toggle_counting, style="LargeButton.TButton")
        # 放置在第0行第3列
        self.btn_count.grid(row=0, column=3, padx=5, pady=5)  

        # 新增：CSV导出按钮
        self.btn_export = ttk.Button(self, text="一键导出CSV", command=self.export_to_csv, style="LargeButton.TButton")
        self.btn_export.grid(row=0, column=4, padx=5, pady=5)  

        # -------------------------- 第二行：操作提示 --------------------------
        self.lbl_hint = ttk.Label(self, text="操作：①选摄像头→②启动预览→③调叉丝→④计数→⑤导出数据")
        # 跨5列显示（覆盖第0-4列），放置在第1行
        self.lbl_hint.grid(row=1, column=0, columnspan=5, pady=5)  

        # -------------------------- 第三、四、五、六、七行：结果显示区 --------------------------
        # 条纹计数（记录明暗交替次数）
        self.lbl_stripe = ttk.Label(self, text="条纹计数：")  # 标签
        self.lbl_stripe.grid(row=2, column=0, padx=5, pady=5)  # 第2行第0列
        self.txt_stripe = ttk.Entry(self, width=10)  # 输入框（宽度10字符）
        self.txt_stripe.grid(row=2, column=1, padx=5, pady=5)  # 第2行第1列
        self.txt_stripe.config(state="readonly")  # 设置为只读，防止手动修改

        # 新增：马达控制按钮
        self.btn_run_motor = ttk.Button(self, text="启动马达", command=self.RunMotor, style="LargeButton.TButton")
        self.btn_run_motor.grid(row=2, column=2, padx=5, pady=5)
        
        self.btn_stop_motor = ttk.Button(self, text="停止马达", command=self.StopMotor, style="LargeButton.TButton")
        self.btn_stop_motor.grid(row=2, column=3, padx=5, pady=5)

        # 暗纹圈数（由条纹计数计算得到：每2次交替对应1级暗纹）
        self.lbl_ring = ttk.Label(self, text="暗纹圈数：")  # 标签
        self.lbl_ring.grid(row=3, column=0, padx=5, pady=5)  # 第3行第0列
        self.txt_ring = ttk.Entry(self, width=10)  # 输入框
        self.txt_ring.grid(row=3, column=1, padx=5, pady=5)  # 第3行第1列
        self.txt_ring.config(state="readonly")  # 设置为只读

        # 计时显示（记录计数过程的时长）
        self.lbl_timer = ttk.Label(self, text="计时（秒）：")  # 标签
        self.lbl_timer.grid(row=4, column=0, padx=5, pady=5)  # 第4行第0列
        self.txt_timer = ttk.Entry(self, width=10)  # 输入框
        self.txt_timer.grid(row=4, column=1, padx=5, pady=5)  # 第4行第1列
        self.txt_timer.insert(0, "0.00")  # 初始显示0.00秒
        self.txt_timer.config(state="readonly")  # 设置为只读

        # 新增：比例尺控制（输入框+滑动条）
        self.lbl_scale = ttk.Label(self, text="比例尺：")  # 标签
        self.lbl_scale.grid(row=5, column=0, padx=5, pady=5)  # 第5行第0列
        
        self.scale_var = tk.DoubleVar(value=0.005)  # 绑定比例尺数值
        self.txt_scale = ttk.Entry(self, textvariable=self.scale_var, width=10)  # 输入框
        self.txt_scale.grid(row=5, column=1, padx=5, pady=5)  # 第5行第1列
        # 绑定输入验证
        vcmd = (self.register(self.validate_scale), '%P')
        self.txt_scale.config(validate="focusout", validatecommand=vcmd)
        
        # 滑动条
        self.scale_slider = ttk.Scale(
            self, 
            from_=0.001,  # 最小值
            to=10.0,     # 最大值
            value=1.0,   # 默认值
            orient="horizontal",  # 水平方向
            length=200,  # 长度
            command=self.update_scale_from_slider  # 滑动时触发的函数
        )
        self.scale_slider.grid(row=5, column=2, columnspan=2, padx=5, pady=5, sticky="ew")  # 跨2列显示

        # 新增：亮度阈值控制（标签+滑动条）
        self.lbl_brightness = ttk.Label(self, text="亮度阈值：")  # 标签
        self.lbl_brightness.grid(row=6, column=0, padx=5, pady=5)  # 第6行第0列
        
        self.brightness_var = tk.IntVar(value=55)  # 绑定亮度阈值数值
        self.txt_brightness = ttk.Entry(self, textvariable=self.brightness_var, width=10)  # 输入框
        self.txt_brightness.grid(row=6, column=1, padx=5, pady=5)  # 第6行第1列
        # 绑定输入验证
        brightness_vcmd = (self.register(self.validate_brightness), '%P')
        self.txt_brightness.config(validate="focusout", validatecommand=brightness_vcmd)
        
        # 亮度阈值滑动条（0-255，步长1）
        self.brightness_slider = ttk.Scale(
            self, 
            from_=0,     # 最小值
            to=255,      # 最大值
            value=128,   # 默认值
            orient="horizontal",  # 水平方向
            length=200,  # 长度
            command=self.update_brightness_from_slider  # 滑动时触发的函数
        )
        self.brightness_slider.grid(row=6, column=2, columnspan=2, padx=5, pady=5, sticky="ew")  # 跨2列显示

        # -------------------------- 第八、九行：3列数据列表 --------------------------
        # 列表标题
        ttk.Label(self, text="暗纹序号和直径").grid(row=7, column=0, padx=5, pady=5, sticky="w")  # 左对齐（sticky="w"）
        # 创建Treeview控件作为3列列表，显示表头（show="headings"），高度为6行
        self.new_list = ttk.Treeview(self, columns=("col1", "col2", "col3"), show="headings", height=12)
        self.new_list.heading("col1", text="暗纹序号")  # 设置第1列表头文本
        self.new_list.heading("col2", text="参考距离/cm")  # 设置第2列表头文本
        self.new_list.heading("col3", text="流经时间t/s")  # 设置第3列表头文本
        self.new_list.column("col1", width=160, anchor="center")  # 调整列宽以适应20号字体
        self.new_list.column("col2", width=160, anchor="center")  # 调整列宽以适应20号字体
        self.new_list.column("col3", width=160, anchor="center")  # 调整列宽以适应20号字体
        # 跨5列显示，放置在第8行
        self.new_list.grid(row=8, column=0, columnspan=5, padx=5, pady=5)  

    # 验证比例尺输入
    def validate_scale(self, value):
        """验证比例尺输入是否在0.001-10范围内"""
        try:
            val = float(value)
            if 0.001 <= val <= 10.0:
                self.scale_ratio = val  # 更新比例尺变量
                self.scale_slider.set(val)  # 同步更新滑动条
                return True
            else:
                messagebox.showwarning("输入错误", "比例尺必须在0.001-10之间")
                self.txt_scale.delete(0, tk.END)
                self.txt_scale.insert(0, str(self.scale_ratio))
                return False
        except ValueError:
            messagebox.showwarning("输入错误", "请输入有效的数字")
            self.txt_scale.delete(0, tk.END)
            self.txt_scale.insert(0, str(self.scale_ratio))
            return False

    # 从滑动条更新比例尺
    def update_scale_from_slider(self, value):
        """从滑动条更新比例尺数值到输入框和变量"""
        val = round(float(value), 3)  # 保留3位小数
        self.scale_ratio = val  # 更新变量
        self.scale_var.set(val)  # 同步更新输入框

    # 验证亮度阈值输入
    def validate_brightness(self, value):
        """验证亮度阈值输入是否在0-255范围内"""
        try:
            val = int(value)
            if 0 <= val <= 255:
                self.brightness_threshold = val  # 更新亮度阈值变量
                self.brightness_slider.set(val)  # 同步更新滑动条
                return True
            else:
                messagebox.showwarning("输入错误", "亮度阈值必须在0-255之间")
                self.txt_brightness.delete(0, tk.END)
                self.txt_brightness.insert(0, str(self.brightness_threshold))
                return False
        except ValueError:
            messagebox.showwarning("输入错误", "请输入有效的整数")
            self.txt_brightness.delete(0, tk.END)
            self.txt_brightness.insert(0, str(self.brightness_threshold))
            return False

    # 【重要修改点】从滑动条更新亮度阈值
    def update_brightness_from_slider(self, value):
        """从滑动条更新亮度阈值数值到输入框和变量"""
        val = int(round(float(value)))  # 转为整数
        self.brightness_threshold = val  # 更新变量
        self.brightness_var.set(val)  # 同步更新输入框

    # 枚举并返回所有可用的摄像头索引列表
    def list_cameras(self):
        """
        枚举并返回所有可用的摄像头索引列表：
        1. 从索引0开始，逐个尝试打开摄像头
        2. 若摄像头可打开且能读取图像，则视为可用，记录其索引
        3. 更新摄像头选择下拉框（仅显示序号），默认选中第一个可用摄像头
        4. 若未检测到摄像头，弹出错误提示
        返回值：可用摄像头索引的列表（如[0, 1]表示有两个可用摄像头）
        """
        cameras = []  # 存储可用摄像头索引的列表
        index = 0  # 从索引0开始检测
        while True:
            # 尝试打开索引为index的摄像头
            cap = cv2.VideoCapture(index)
            if cap.isOpened():  # 若摄像头可成功打开
                ret, _ = cap.read()  # 尝试读取一帧图像（ret为读取成功标志）
                if ret:  # 若读取成功，说明摄像头可用
                    cameras.append(index)  # 将索引添加到可用列表
                cap.release()  # 释放摄像头资源（避免占用）
            else:
                break  # 若无法打开摄像头，说明后续索引无设备，退出循环
            index += 1  # 检测下一个索引
        # 若存在可用摄像头，更新下拉框选项
        if cameras:
            self.cb_cam["values"] = cameras  # 设置下拉框选项为可用索引
            self.cam_var.set(cameras[0])  # 默认选中第一个摄像头
        else:
            # 无可用摄像头时弹出错误提示
            messagebox.showerror("错误", "未检测到摄像头！")  
        return cameras  # 返回可用摄像头索引列表

    # 启动摄像头预览
    def start_camera(self):
        """
        启动摄像头预览：
        1. 从下拉框获取用户选中的摄像头索引
        2. 设置摄像头运行标志为True
        3. 创建并启动新线程，执行camera_loop方法（避免阻塞主线程导致界面卡顿）
        """
        # 从下拉框获取选中的摄像头索引（转为整数）
        self.selected_cam = int(self.cam_var.get())
        self.camera_running = True  # 设置摄像头运行标志为True
        # 创建线程：目标函数为camera_loop（摄像头采集循环），设为守护线程（随主线程退出）
        threading.Thread(target=self.camera_loop, daemon=True).start()

    # 摄像头采集循环（线程函数）
    def camera_loop(self):
        """
        摄像头采集循环（线程函数）：
        1. 打开选中的摄像头
        2. 循环读取摄像头帧，若读取成功则缓存并处理
        3. 若处于计数状态且叉丝坐标已初始化，调用update_stripe_count检测条纹变化
        4. 调用update_view方法更新图像显示（绘制叉丝）
        5. 控制帧率（延迟50ms，约20帧/秒）
        6. 循环结束后释放摄像头资源
        """
        # 打开选中的摄像头
        cap = cv2.VideoCapture(self.selected_cam)

        # 【重要修改点】强行指定摄像头分辨率
        cap.set(3, 1500)
        cap.set(4, 900)

        if not cap.isOpened():  # 若无法打开摄像头
            # 弹出错误提示（通过after(0, ...)确保在主线程显示）
            messagebox.showerror("错误", f"无法打开摄像头（{self.selected_cam}）！")  
            return  # 退出线程

        # 循环采集图像（直到摄像头运行标志为False）
        while self.camera_running:
            ret, frame = cap.read()  # 读取一帧图像（ret：读取成功标志；frame：图像数据）
            if ret:  # 若读取成功
                self.frame = frame  # 缓存当前帧
                # 若处于计数状态且叉丝坐标已初始化，检测条纹变化
                if self.counting and self.cross_x is not None and self.cross_y is not None:
                    self.update_stripe_count(frame)  # 检测条纹变化并计数
                self.update_view(frame)  # 更新图像显示（绘制叉丝并展示）
            time.sleep(0.05)  # 延迟50ms，控制帧率（避免CPU占用过高）

        cap.release()  # 循环结束后释放摄像头资源

    # 更新条纹计数
    def update_stripe_count(self, frame):
        """
        更新条纹计数：
        1. 将彩色图像转为灰度图（简化亮度判断）
        2. 检查叉丝坐标是否在图像范围内（防止越界）
        3. 获取叉丝中心位置的灰度值，以亮度阈值判断亮度状态（>阈值为亮，否则为暗）
        4. 若当前亮度状态与上一帧不同（明暗交替），则条纹计数器+1，并触发界面更新
        5. 更新上一帧亮度状态为当前状态
        参数：frame - 当前摄像头采集的一帧图像（BGR格式）
        """
        # 将彩色图像转为灰度图（灰度值范围0-255，0为黑，255为白）
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]  # 获取图像的高度和宽度（像素）
        # 检查叉丝坐标是否在图像范围内（防止数组越界错误）
        if not (0 <= self.cross_y < h and 0 <= self.cross_x < w):
            return  # 坐标越界则退出

        # 【重要修改点】使用滑动条控制的亮度阈值
        # 获取叉丝中心位置的像素灰度值
        pixel = gray[self.cross_y, self.cross_x]  
        # 以亮度阈值判断亮度状态（>阈值为亮，否则为暗）
        current_bright = pixel > self.brightness_threshold  


        # 若上一帧亮度状态已记录，且当前状态与上一状态不同（明暗交替）
        if self.last_brightness is not None and current_bright != self.last_brightness:
            self.stripe_counter += 1  # 条纹变化计数器+1

            # 调用after(0, ...)确保在主线程更新界面（避免多线程冲突）
            self.after(0, self.update_count_display)

        self.last_brightness = current_bright  # 更新上一帧亮度状态为当前状态

    # 【重要修改点】实时更新条纹计数和暗纹圈数的界面显示
    def update_count_display(self):
        """
        实时更新条纹计数和暗纹圈数的界面显示：
        1. 计算暗纹圈数（条纹计数//2，每2次交替对应1级暗纹）
        2. 临时解除输入框只读状态，更新内容后恢复只读
        （输入框默认只读，仅程序可通过此方法更新）
        """
        
        # 瞎猜的
        global temp_time1
        global essential_time
        global temp_time2

        # 计算暗纹圈数：每2次明暗交替对应1级暗纹
        dark_ring = self.stripe_counter // 2  

        # 【重要修改点】
        # 更新条纹计数显示
        self.txt_stripe.config(state="normal")  # 临时开启可编辑状态
        self.txt_stripe.delete(0, tk.END)  # 清空原有内容
        self.txt_stripe.insert(0, str(self.stripe_counter))  # 插入最新计数

        global whether_first            # 是否是第一次变化
        # self.stripe_counter

        if ( self.stripe_counter % 2) == 0:   # 明入暗

            if whether_first == 2:
                whether_first = 1         # 第一次不要算
                
            else:

                temp_time1 = self.elapsed_time      # 获取叉丝移入暗条纹时的时刻
                # print( "temp_time1 = " , temp_time1 )

        else:                                      # 暗入明

            if whether_first == 1:        # 因为第一次不要计算
                whether_first = 0

            else:
                temp_time2 = self.elapsed_time
                # print( "temp_time2 = " , temp_time2 )  # 获取叉丝移出暗条纹时的时刻
                essential_time = 0.5 * ( temp_time1 + temp_time2 )
                dark_delta_t = temp_time2 - temp_time1
                # print(dark_delta_t)
                dark_delta_t_vector.append( dark_delta_t )
                # print(dark_delta_t_vector)
                # print( "essential_time = " , essential_time , "\n" )
                velocity = self.scale_ratio * essential_time

                self.add_to_list(
                f"{self.stripe_counter//2}",  # 第1列
                f"{velocity:.5f}",  # 第2列
                f"{essential_time:.5f}" # 第3列
                )

                

            # print( "temp_time1 = " , temp_time1 )

        self.txt_stripe.config(state="readonly")  # 恢复只读状态

        # 【重要修改点】
        # 实时更新暗纹圈数显示

        """self.add_to_list(
            f"条纹计数: {self.stripe_counter}",  # 第1列
            f"暗纹圈数: {self.stripe_counter//2}",  # 第2列
            f"耗时: {self.elapsed_time:.5f}s"  # 第3列
        )"""

        self.txt_ring.config(state="normal")  # 临时开启可编辑状态
        self.txt_ring.delete(0, tk.END)  # 清空原有内容
        self.txt_ring.insert(0, str(dark_ring))  # 插入计算得到的暗纹圈数
        self.txt_ring.config(state="readonly")  # 恢复只读状态

    # 更新图像显示
    def update_view(self, frame):
        """
        更新图像显示：
        1. 若叉丝坐标未初始化，将其设为图像中心
        2. 在图像上绘制蓝绿色十字叉丝（横线和竖线，长度100像素，线宽1像素）
        3. 转换图像格式（OpenCV的BGR→PIL的RGB→Tkinter可显示格式）
        4. 在图像显示区更新图像，并保留引用（防止被垃圾回收）
        参数：frame - 当前需要显示的图像（BGR格式）
        """
        # 若叉丝坐标未初始化，将其设为图像中心
        if self.cross_x is None or self.cross_y is None:
            h, w = frame.shape[:2]  # 获取图像高度和宽度
            self.cross_x = w // 2  # X坐标设为宽度的一半（中心）
            self.cross_y = h // 2  # Y坐标设为高度的一半（中心）

        # 在图像上绘制红色十字叉丝（BGR格式中红色为(0,0,255)）
        # 横线：从(cross_x-20, cross_y)到(cross_x+20, cross_y)（长度40像素）
        cv2.line(frame, (self.cross_x - 50, self.cross_y),
                 (self.cross_x + 50, self.cross_y), (255, 255, 0), 1)  # 线宽1像素
        # 竖线：从(cross_x, cross_y-20)到(cross_x, cross_y+20)（长度40像素）
        cv2.line(frame, (self.cross_x, self.cross_y - 50),
                 (self.cross_x, self.cross_y + 50), (255, 255, 0), 1)  # 线宽1像素

        # 图像格式转换（OpenCV默认BGR格式，需转为RGB才能被PIL正确处理）
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)  # BGR→RGB
        img_pil = Image.fromarray(frame_rgb)  # 转为PIL图像对象
        img_tk = ImageTk.PhotoImage(img_pil)  # 转为Tkinter可显示的图像格式

        # 更新Label控件的图像，并保留图像引用（防止被Python垃圾回收机制删除）
        self.lbl_view.config(image=img_tk)
        self.lbl_view.image = img_tk

        # 处理阈值分割图像并显示
        self.update_threshold_view(frame)

    # 更新阈值分割图像显示
    def update_threshold_view(self, frame):
        # 转为灰度图
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # 应用阈值分割：大于阈值的为白色(255)，小于等于的为黑色(0)
        _, thresholded = cv2.threshold(gray, self.brightness_threshold, 255, cv2.THRESH_BINARY)
        # 转为RGB格式以便显示
        thresholded_rgb = cv2.cvtColor(thresholded, cv2.COLOR_GRAY2RGB)
        # 转换为Tkinter可显示格式
        img_pil = Image.fromarray(thresholded_rgb)
        img_tk = ImageTk.PhotoImage(img_pil)
        # 更新阈值窗口图像
        self.threshold_label.config(image=img_tk)
        self.threshold_label.image = img_tk

    # 计时更新逻辑
    def update_timer_display(self):
        """
        计时更新逻辑：
        1. 若计时器正在运行，计算已流逝时间（当前时间戳 - 计数开始时间戳）
        2. 临时解除计时输入框只读状态，更新显示为保留3位小数的时间
        3. 恢复输入框只读状态
        4. 10ms后再次调用自身，实现持续更新（类似循环，确保计时精度）
        """
        if self.timer_running:  # 若计时器正在运行
            # 计算已流逝时间（当前时间 - 计数开始时间）
            self.elapsed_time = time.time() - self.start_time  
            self.txt_timer.config(state="normal")  # 临时开启可编辑状态
            self.txt_timer.delete(0, tk.END)  # 清空原有内容
            self.txt_timer.insert(0, f"{self.elapsed_time}")  # 插入保留2位小数的时间
            self.txt_timer.config(state="readonly")  # 恢复只读状态
            # 10ms后再次调用自身，实现持续更新（通过after确保在主线程执行）
            self.after(10, self.update_timer_display)

    # 计数功能的启停切换
    def toggle_counting(self):
        """
        计数功能的启停切换：
        1. 开始计数：重置计数器、清空上一帧亮度状态、初始化显示为0，启动计时器
        2. 停止计数：停止计时器，计算最终暗纹圈数，弹出结果提示框
        """
        self.counting = not self.counting  # 切换计数状态（取反）
        if self.counting:  # 若切换为开始计数
            # 初始化计数相关参数
            self.stripe_counter = 0  # 重置条纹计数器为0
            self.last_brightness = None  # 清空上一帧亮度状态
            self.update_count_display()  # 立即更新界面显示（初始化为0）
            # 启动计时
            self.start_time = time.time()  # 记录开始时间戳
            self.timer_running = True  # 设置计时器运行标志为True
            self.update_timer_display()  # 启动计时器更新
            # 弹出提示框，告知用户计数已开始
            messagebox.showinfo("提示", "开始计数！条纹计数将实时更新。")  
        else:  # 若切换为停止计数
            self.timer_running = False  # 停止计时器
            dark_ring = self.stripe_counter // 2  # 计算最终暗纹圈数
            # 弹出结果提示框，显示计数结果、暗纹圈数和总时间
            messagebox.showinfo("结果",
                                f"计数结束！\n最终条纹变化：{self.stripe_counter} 次\n最终暗纹圈数：{dark_ring} 级\n总时间：{self.elapsed_time}秒")

    # -------------------------- 鼠标交互方法：控制十字叉丝拖动 --------------------------

    # 鼠标左键按下事件
    def on_mouse_press(self, event):
        """
        鼠标左键按下事件：
        1. 若摄像头已启动（存在图像），标记为拖动状态
        2. 记录鼠标按下时的坐标（用于计算拖动偏移）
        3. 若叉丝坐标未初始化，将其设为鼠标按下的位置
        参数：event - 鼠标事件对象（包含坐标等信息）
        """
        if self.frame is not None:  # 若已有图像（摄像头已启动）
            self.dragging = True  # 标记为拖动中
            self.drag_start_x = event.x  # 记录鼠标按下时的X坐标
            self.drag_start_y = event.y  # 记录鼠标按下时的Y坐标
            # 若叉丝坐标未初始化，将其设为鼠标按下的位置
            if self.cross_x is None or self.cross_y is None:
                self.cross_x = event.x
                self.cross_y = event.y

    # 鼠标左键拖动事件
    def on_mouse_drag(self, event):
        """
        鼠标左键拖动事件：
        1. 若处于拖动状态且摄像头已启动，计算拖动偏移量（当前坐标 - 起始坐标）
        2. 根据偏移量更新叉丝坐标
        3. 更新拖动起始坐标（为下一次计算偏移）
        4. 限制叉丝坐标在图像范围内（边缘预留20像素，避免叉丝超出显示）
        参数：event - 鼠标事件对象
        """
        # 若处于拖动状态且摄像头已启动
        if self.dragging and self.frame is not None:
            dx = event.x - self.drag_start_x  # 计算X方向拖动偏移
            dy = event.y - self.drag_start_y  # 计算Y方向拖动偏移
            self.cross_x += dx  # 更新叉丝X坐标
            self.cross_y += dy  # 更新叉丝Y坐标
            self.drag_start_x = event.x  # 更新拖动起始X坐标
            self.drag_start_y = event.y  # 更新拖动起始Y坐标

            # 预览画面宽度
            w = 1500
            h = 900

            # 限制叉丝坐标在图像内（边缘预留20像素）
            self.cross_x = max(20, min(self.cross_x, w - 20))
            self.cross_y = max(20, min(self.cross_y, h - 20))

    # 鼠标左键释放事件
    def on_mouse_release(self, event):
        """
        鼠标左键释放事件：
        1. 标记为结束拖动状态
        参数：event - 鼠标事件对象
        """
        self.dragging = False  # 标记为未拖动

    # -------------------------- 键盘控制方法：通过WASD键微调叉丝位置 --------------------------
    # 键盘按键按下事件
    def on_key_press(self, event):
        """
        键盘按键按下事件：
        1. 根据W/A/S/D键调整叉丝位置（W上移，S下移，A左移，D右移）
        2. 限制叉丝坐标在图像范围内（边缘预留20像素）
        参数：event - 键盘事件对象（包含按键信息）
        """
        # 若叉丝坐标未初始化，直接返回
        if self.cross_x is None or self.cross_y is None:
            return
        key = event.char.lower()  # 将按键转为小写（统一处理大小写）
        # 获取图像尺寸（若未获取到，使用默认值480x640）
        h, w = self.frame.shape[:2] if self.frame is not None else (480, 640)
        # 根据按键调整叉丝坐标（限制在图像内，边缘预留20像素）
        if key == 'w':  # W键：上移（Y坐标减小）
            self.cross_y = max(20, self.cross_y - self.move_step)
        elif key == 's':  # S键：下移（Y坐标增大）
            self.cross_y = min(h - 20, self.cross_y + self.move_step)
        elif key == 'a':  # A键：左移（X坐标减小）
            self.cross_x = max(20, self.cross_x - self.move_step)
        elif key == 'd':  # D键：右移（X坐标增大）
            self.cross_x = min(w - 20, self.cross_x + self.move_step)

    # 窗口关闭事件处理
    def on_close(self):
        """
        窗口关闭事件处理：
        1. 停止摄像头（设置运行标志为False）
        2. 停止计时器（设置运行标志为False）
        3. 销毁窗口，结束程序
        """
        self.camera_running = False  # 停止摄像头
        self.timer_running = False  # 停止计时器
        self.threshold_window.destroy()  # 销毁阈值窗口
        self.camera_window.destroy()  # 销毁摄像头预览窗口
        self.destroy()  # 销毁主窗口，结束程序

if __name__ == "__main__":
    # 程序入口：创建应用实例，绑定窗口关闭事件，启动主循环
    app = NewtonRingExperiment()
    # 绑定窗口关闭事件到on_close方法（确保关闭时释放资源）
    app.protocol("WM_DELETE_WINDOW", app.on_close)  
    app.mainloop()  # 启动Tkinter主循环（持续监听并处理事件）
