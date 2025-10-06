import cv2 #opencv读取的格式是BGR
import matplotlib.pyplot as plt
import numpy as np

import serial

import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageTk
import threading

import time, csv, os
from datetime import datetime
import data_processing.sheet_processing as dp
import shutil, tempfile

# def cv_show(name,img):
#     cv2.imshow(name,img) 
#     cv2.waitKey(0) 
#     cv2.destroyAllWindows()

# 这些变量需要通过GUI来修改
video_source = 0
threshold = 32

vc = cv2.VideoCapture(video_source)
# 检查是否打开正确
if vc.isOpened(): 
    open, frame = vc.read()
    if open:
        # 获取帧的宽度和高度
        height, width = frame.shape[:2]
        # 计算中点坐标
        mid_x = width // 2
        mid_y = height // 2
        print(f"帧的中点坐标为: ({mid_x}, {mid_y})")
else:
    open = False

while open:
    ret, frame = vc.read()
    if frame is None:
        break
    if ret == True:
        
        # 显示原图
        cv2.imshow('raw', frame)

        # 显示中间那块儿        
        cat = frame[mid_y-180:mid_y+180,mid_x-180:mid_x+180] 
        cv2.imshow('cut', cat)

        '''
        # 原来的方法：阈值分割二值化。127为阈值
        gray = cv2.cvtColor(frame,  cv2.COLOR_BGR2GRAY)
        ret, thresh = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY_INV)
        cv2.imshow('thresh', thresh)
        '''

        '''
        # 中值滤波可以去除小点点
        img = frame
        img = cv2.medianBlur(img, 3)  # 中值滤波
        cv2.imshow('med', img)
        '''

        # 转换为灰度图
        gray = cv2.cvtColor(cat, cv2.COLOR_BGR2GRAY)
        sobelx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)       # 需要调整：卷积核边长
        
        # 取绝对值并转换为8位整数（0-255）
        sobelx_abs = np.absolute(sobelx)
        sobelx_scaled = np.uint8(255 * sobelx_abs / np.max(sobelx_abs))
        
        # 二值化处理：梯度高于阈值的为白色(255)，否则为黑色(0)
        ret, binary = cv2.threshold(sobelx_scaled, threshold, 255, cv2.THRESH_BINARY)
        cv2.imshow('pcd', binary)

        

        #Esc键退出
        if cv2.waitKey(100) & 0xFF == 27:
            break

vc.release()
cv2.destroyAllWindows()