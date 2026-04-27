import tkinter as tk
from tkinter import ttk, messagebox
import subprocess
import re
import threading
import ipaddress
import json
import os
import tempfile
import logging
import datetime
import sys
from pathlib import Path
from typing import List, Dict, Tuple

# 处理打包后的路径问题
try:
    # PyInstaller打包后的路径
    base_path = sys._MEIPASS
except Exception:
    # 开发环境的路径
    base_path = os.path.abspath(os.path.dirname(__file__))

class VPNRouteManager:
    def __init__(self, root):
        self.root = root

        # 版本信息处理
        # 如果是打包后的版本，使用打包时的时间作为编译时间
        # 如果是开发版本，使用运行时的时间
        try:
            # 检查是否是打包版本
            if hasattr(sys, '_MEIPASS'):
                # 打包版本：使用打包时的时间戳
                # 这里我们使用文件修改时间作为编译时间
                exe_path = sys.executable
                if os.path.exists(exe_path):
                    build_timestamp = os.path.getmtime(exe_path)
                    self.build_time = datetime.datetime.fromtimestamp(build_timestamp).strftime("%Y-%m-%d %H:%M:%S")
                else:
                    self.build_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self.version = "1.0.0"
            else:
                # 开发版本：使用运行时的时间
                self.version = "1.0.0(development)"
                self.build_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            # 异常情况下使用默认值
            self.version = "1.0.0"
            self.build_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 设置窗口标题，包含版本号
        self.root.title(f"Windows 路由管理器 v{self.version}")
        self.root.geometry("1000x700")

        # 存储路由信息
        self.routes = []
        self.filtered_routes = []
        self.route_vars = []
        self.disabled_routes = []  # 存储禁用的路由
        self.disabled_route_vars = []  # 存储禁用路由的复选框变量
        self.whitelist_routes = []  # 存储白名单路由

        # 获取用户应用缓存目录
        self.app_data_dir = self._get_app_data_dir()

        # 禁用路由配置文件路径
        self.disabled_routes_file = os.path.join(self.app_data_dir, "disabled_routes.json")

        # 白名单配置文件路径
        self.whitelist_file = os.path.join(self.app_data_dir, "route_whitelist.json")

        # 日志文件路径
        self.log_file = os.path.join(self.app_data_dir, "vpn_route_manager.log")

        # 接口索引缓存字典 {interface_ip: interface_index}
        self.interface_index_cache = {}

        # 配置日志记录
        self._setup_logging()

        # 创建界面
        self.create_widgets()

        # 加载禁用的路由
        self.load_disabled_routes()

        # 加载白名单路由
        self.load_whitelist_routes()

        # 加载路由表
        self.load_routes()

    def create_widgets(self):
        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 过滤器框架
        filter_frame = ttk.LabelFrame(main_frame, text="过滤器", padding="10")
        filter_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))

        # IP版本过滤器
        ttk.Label(filter_frame, text="IP版本:").grid(row=0, column=0, padx=(0, 5))
        self.ip_version_var = tk.StringVar(value="全部")
        ip_versions = ["全部", "IPv4", "IPv6"]
        for i, version in enumerate(ip_versions):
            ttk.Radiobutton(filter_frame, text=version, variable=self.ip_version_var,
                          value=version, command=self.apply_filters).grid(row=0, column=i+1, padx=5)

        # 网关过滤器
        ttk.Label(filter_frame, text="网关:").grid(row=1, column=0, padx=(0, 5), pady=(10, 0))
        self.gateway_var = tk.StringVar()
        self.gateway_combo = ttk.Combobox(filter_frame, textvariable=self.gateway_var, width=20)
        self.gateway_combo.grid(row=1, column=1, columnspan=2, sticky=(tk.W, tk.E), pady=(10, 0))
        self.gateway_combo.bind('<<ComboboxSelected>>', lambda e: self.apply_filters())
        self.gateway_var.trace('w', lambda *args: self.apply_filters())

        # 接口过滤器
        ttk.Label(filter_frame, text="接口:").grid(row=1, column=3, padx=(20, 5), pady=(10, 0))
        self.interface_var = tk.StringVar()
        self.interface_combo = ttk.Combobox(filter_frame, textvariable=self.interface_var, width=15)
        self.interface_combo.grid(row=1, column=4, columnspan=2, sticky=(tk.W, tk.E), pady=(10, 0))
        self.interface_combo.bind('<<ComboboxSelected>>', lambda e: self.apply_filters())
        self.interface_var.trace('w', lambda *args: self.apply_filters())

        # 清除过滤器按钮
        ttk.Button(filter_frame, text="清除过滤器", command=self.clear_filters).grid(row=1, column=6, padx=(20, 0), pady=(10, 0))

        # 禁用过滤路由按钮
        ttk.Button(filter_frame, text="禁用过滤路由", command=self.disable_filtered_routes).grid(row=1, column=7, padx=(10, 0), pady=(10, 0))

        # 刷新按钮
        ttk.Button(filter_frame, text="刷新路由表", command=self.refresh_routes).grid(row=1, column=8, padx=(10, 0), pady=(10, 0))

        # 创建标签页
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(10, 0))

        # 路由表框架
        route_frame = ttk.LabelFrame(self.notebook, text="路由表", padding="10")

        # 创建Treeview
        columns = ('启用', '网络目标', '网络掩码', '网关', '接口', '跃点数', 'IP版本')
        self.route_tree = ttk.Treeview(route_frame, columns=columns, show='headings', height=20)

        # 设置列标题和宽度
        column_widths = {'启用': 50, '网络目标': 150, '网络掩码': 150, '网关': 150, '接口': 100, '跃点数': 80, 'IP版本': 80}
        for col in columns:
            self.route_tree.heading(col, text=col)
            self.route_tree.column(col, width=column_widths[col])

        # 滚动条
        scrollbar = ttk.Scrollbar(route_frame, orient=tk.VERTICAL, command=self.route_tree.yview)
        self.route_tree.configure(yscrollcommand=scrollbar.set)

        # 放置Treeview和滚动条
        self.route_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        # 绑定复选框点击事件
        self.route_tree.bind('<ButtonRelease-1>', self.on_checkbox_click)

        # 配置网格权重
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        route_frame.columnconfigure(0, weight=1)
        route_frame.rowconfigure(0, weight=1)

        # 将路由表框架添加到第一个标签页
        self.notebook.add(route_frame, text="路由表")

        # 创建禁用路由列表标签页
        self.create_disabled_routes_tab()

        # 创建白名单配置标签页
        self.create_whitelist_tab()

        # 配置根窗口列权重，确保主框架填充整个窗口
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        # 添加状态栏，显示版本和编译时间
        status_frame = ttk.Frame(self.root, padding="5")
        status_frame.grid(row=1, column=0, sticky=(tk.W, tk.E))

        version_label = ttk.Label(status_frame, text=f"版本: v{self.version}")
        version_label.pack(side=tk.LEFT, padx=10)

        build_label = ttk.Label(status_frame, text=f"编译时间: {self.build_time}")
        build_label.pack(side=tk.LEFT, padx=10)

        # 配置状态栏权重
        self.root.rowconfigure(1, weight=0)

    def load_routes(self):
        """加载路由表"""
        try:
            # 保存当前路由状态
            saved_states = self._save_route_states()

            # 获取IPv4路由
            ipv4_routes = self.get_routes('IPv4')
            # 获取IPv6路由
            ipv6_routes = self.get_routes('IPv6')

            self.routes = ipv4_routes + ipv6_routes
            self.route_vars = []

            # 提取网关和接口列表用于过滤器
            gateways = set()
            interfaces = set()

            for route in self.routes:
                gateways.add(route['网关'])
                interfaces.add(route['接口'])

                # 检查是否有保存的状态
                route_key = self._get_route_key(route)
                saved_state = saved_states.get(route_key, True)  # 默认为启用
                self.route_vars.append(tk.BooleanVar(value=saved_state))

            # 更新过滤器下拉框
            self.gateway_combo['values'] = sorted(gateways)
            self.interface_combo['values'] = sorted(interfaces)

            # 应用过滤器并显示
            self.apply_filters()

        except Exception as e:
            messagebox.showerror("错误", f"加载路由表失败: {str(e)}")

    def _save_route_states(self):
        """保存当前路由状态"""
        states = {}
        for i, route in enumerate(self.routes):
            if i < len(self.route_vars):
                route_key = self._get_route_key(route)
                states[route_key] = self.route_vars[i].get()
        return states

    def _get_route_key(self, route):
        """获取路由的唯一标识键"""
        # 使用网络目标、网关、接口和IP版本作为唯一标识
        return f"{route['网络目标']}|{route['网关']}|{route['接口']}|{route['IP版本']}"

    def _get_whitelist_key(self, route):
        """获取白名单路由的唯一标识键（只匹配网络目标和网络掩码）"""
        # 只使用网络目标和网络掩码作为唯一标识
        return f"{route['网络目标']}|{route['网络掩码']}"

    def _get_interface_index(self, interface_ip):
        """获取指定接口IP地址的接口索引"""
        try:
            # 首先检查缓存
            if interface_ip in self.interface_index_cache:
                cached_index = self.interface_index_cache[interface_ip]
                self.log(f"从缓存获取接口索引: {interface_ip} -> {cached_index}")
                return cached_index

            # 缓存中没有，执行查询
            result = subprocess.run(['ipconfig', '/all'], capture_output=True, text=True, encoding='gbk', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)
            output = result.stdout

            # 查找IPv4地址行并获取接口索引
            lines = output.split('\n')
            for i, line in enumerate(lines):
                if 'IPv4 地址' in line and interface_ip in line:
                    # 向上查找适配器名称，然后获取接口索引
                    for j in range(i, max(0, i-10), -1):
                        if '适配器' in lines[j] and ':' in lines[j]:
                            # 从适配器名称中提取接口索引
                            adapter_line = lines[j]
                            adapter_name = adapter_line.split(':')[0].strip()
                            # 去掉"以太网适配器 "前缀
                            if adapter_name.startswith('以太网适配器 '):
                                adapter_name = adapter_name.replace('以太网适配器 ', '').strip()
                            # 去掉"适配器 "前缀
                            if adapter_name.startswith('适配器 '):
                                adapter_name = adapter_name.replace('适配器 ', '').strip()
                            # 获取接口索引
                            self.log(f"找到适配器: {adapter_name}")
                            interface_index = self._get_index_from_adapter_name(adapter_name)

                            # 将结果存入缓存
                            if interface_index is not None:
                                self.interface_index_cache[interface_ip] = interface_index
                                self.log(f"缓存接口索引: {interface_ip} -> {interface_index}")

                            return interface_index

            # 如果没有找到，将None存入缓存避免重复查询
            self.interface_index_cache[interface_ip] = None
            return None
        except Exception as e:
            self.log(f"获取接口索引时出错: {str(e)}")
            return None

    def clear_interface_index_cache(self):
        """清空接口索引缓存"""
        self.interface_index_cache.clear()
        self.log("已清空接口索引缓存")

    def show_progress(self, text="", maximum=100):
        """显示进度条"""
        self.progress_label.config(text=text)
        self.progress_bar['maximum'] = maximum
        self.progress_bar['value'] = 0
        self.progress_bar.grid()
        self.progress_label.grid()
        self.root.update_idletasks()

    def update_progress(self, value, text=None):
        """更新进度条"""
        self.progress_bar['value'] = value
        if text:
            self.progress_label.config(text=text)
        self.root.update_idletasks()

    def hide_progress(self):
        """隐藏进度条"""
        self.progress_bar.grid_remove()
        self.progress_label.grid_remove()
        self.root.update_idletasks()

    def _get_index_from_adapter_name(self, adapter_name):
        """从适配器名称获取接口索引"""
        try:
            # 使用正确的netsh命令获取接口索引，尝试不同的编码
            for encoding in ['gbk', 'utf-8', 'cp936']:
                try:
                    result = subprocess.run(['netsh', 'interface', 'ipv4', 'show', 'interfaces'], capture_output=True, text=True, encoding=encoding, errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)
                    output = result.stdout

                    lines = output.split('\n')
                    for i, line in enumerate(lines):
                        # 跳过标题行
                        if i < 2:
                            continue

                        # 使用正则表达式匹配格式：Idx     Met         MTU          状态                名称
                        parts = re.split(r'\s{2,}', line.strip())
                        if len(parts) >= 5:  # 确保有足够的列
                            interface_idx = parts[0].strip()
                            interface_name = parts[4].strip() if len(parts) > 4 else ''

                            # 检查接口名称是否匹配（改为精确匹配）
                            if adapter_name == interface_name:
                                try:
                                    idx = int(interface_idx)
                                    self.log(f"成功匹配: 适配器'{adapter_name}' -> 接口索引{idx} (使用{encoding}编码)")
                                    return idx
                                except ValueError:
                                    continue
                except Exception:
                    continue

            # 如果所有编码都失败，尝试使用二进制模式
            try:
                result = subprocess.run(['netsh', 'interface', 'ipv4', 'show', 'interfaces'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
                output = result.stdout.decode('utf-8', errors='replace')

                lines = output.split('\n')
                for i, line in enumerate(lines):
                    # 跳过标题行
                    if i < 2:
                        continue

                    # 使用正则表达式匹配格式：Idx     Met         MTU          状态                名称
                    parts = re.split(r'\s{2,}', line.strip())
                    if len(parts) >= 5:  # 确保有足够的列
                        interface_idx = parts[0].strip()
                        interface_name = parts[4].strip() if len(parts) > 4 else ''

                        # 检查接口名称是否匹配（改为精确匹配）
                        if adapter_name == interface_name:
                            try:
                                idx = int(interface_idx)
                                self.log(f"成功匹配: 适配器'{adapter_name}' -> 接口索引{idx} (使用二进制模式)")
                                return idx
                            except ValueError:
                                continue
            except Exception as e:
                self.log(f"二进制模式也失败: {str(e)}")

            self.log(f"未找到适配器 {adapter_name} 对应的接口索引")
            return None
        except Exception as e:
            self.log(f"从适配器名称获取索引时出错: {str(e)}")
            return None

    def get_routes(self, ip_version: str) -> List[Dict]:
        """获取指定IP版本的路由表"""
        routes = []

        try:
            if ip_version == 'IPv4':
                # 执行route print命令获取IPv4路由
                result = subprocess.run(['route', 'print'], capture_output=True, text=True, encoding='gbk', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)
                output = result.stdout

                # 解析IPv4路由表
                lines = output.split('\n')
                in_ipv4_section = False
                in_active_routes = False
                in_permanent_routes = False

                for line in lines:
                    if 'IPv4 路由表' in line:
                        in_ipv4_section = True
                        continue
                    elif 'IPv6 路由表' in line:
                        in_ipv4_section = False
                        break

                    if in_ipv4_section:
                        if '活动路由:' in line:
                            in_active_routes = True
                            in_permanent_routes = False
                            continue
                        elif '永久路由:' in line:
                            in_active_routes = False
                            in_permanent_routes = True
                            continue
                        elif line.startswith('==='):
                            in_active_routes = False
                            in_permanent_routes = False
                            continue

                        if (in_active_routes or in_permanent_routes) and line.strip():
                            # 解析路由条目
                            parts = re.split(r'\s{2,}', line.strip())
                            if len(parts) >= 4:
                                try:
                                    # 验证是否为有效的IP地址
                                    ipaddress.ip_address(parts[0].split('/')[0])

                                    # 处理永久路由格式（网关和跃点数在同一列）
                                    if in_permanent_routes and len(parts) >= 4:
                                        network_parts = parts[0].split()
                                        if len(network_parts) >= 2:
                                            network_target = network_parts[0]
                                            netmask = network_parts[1]
                                            gateway = parts[1] if len(parts) > 1 else ''
                                            metric = parts[2] if len(parts) > 2 else ''
                                            interface = ''  # 永久路由没有接口信息
                                        else:
                                            continue
                                    else:
                                        # 处理活动路由格式
                                        network_target = parts[0]
                                        netmask = parts[1] if len(parts) > 1 else ''
                                        gateway = parts[2] if len(parts) > 2 else ''
                                        interface = parts[3] if len(parts) > 3 else ''
                                        metric = parts[4] if len(parts) > 4 else ''

                                    route = {
                                        '网络目标': network_target,
                                        '网络掩码': netmask,
                                        '网关': gateway,
                                        '接口': interface,
                                        '跃点数': metric,
                                        'IP版本': 'IPv4',
                                        '原始行': line.strip()
                                    }
                                    routes.append(route)
                                except ValueError:
                                    continue

            elif ip_version == 'IPv6':
                # 执行netsh interface ipv6 show route命令获取IPv6路由
                result = subprocess.run(['netsh', 'interface', 'ipv6', 'show', 'route'], creationflags=subprocess.CREATE_NO_WINDOW,
                                      capture_output=True, text=True, encoding='gbk', errors='replace')
                output = result.stdout

                # 解析IPv6路由表
                lines = output.split('\n')

                for line in lines:
                    if line.strip() and not line.startswith('发布') and not line.startswith('活跃'):
                        # 解析IPv6路由条目
                        parts = re.split(r'\s{2,}', line.strip())
                        if len(parts) >= 6:
                            try:
                                # 验证是否为有效的IPv6地址
                                if ':' in parts[0]:
                                    route = {
                                        '网络目标': parts[0],
                                        '网络掩码': parts[1] if len(parts) > 1 else '',
                                        '网关': parts[2] if len(parts) > 2 else '',
                                        '接口': parts[3] if len(parts) > 3 else '',
                                        '跃点数': parts[5] if len(parts) > 5 else '',
                                        'IP版本': 'IPv6',
                                        '原始行': line.strip()
                                    }
                                    routes.append(route)
                            except ValueError:
                                continue

        except Exception as e:
            raise Exception(f"获取{ip_version}路由失败: {str(e)}")

        return routes

    def apply_filters(self):
        """应用过滤器"""
        self.filtered_routes = []

        ip_version_filter = self.ip_version_var.get()
        gateway_filter = self.gateway_var.get().strip()
        interface_filter = self.interface_var.get().strip()

        for i, route in enumerate(self.routes):
            # IP版本过滤
            if ip_version_filter != "全部" and route['IP版本'] != ip_version_filter:
                continue

            # 网关过滤
            if gateway_filter and gateway_filter not in route['网关']:
                continue

            # 接口过滤
            if interface_filter and interface_filter not in route['接口']:
                continue

            self.filtered_routes.append((i, route))

        self.display_routes()

    def clear_filters(self):
        """清除所有过滤器"""
        self.ip_version_var.set("全部")
        self.gateway_var.set("")
        self.interface_var.set("")
        self.apply_filters()

    def display_routes(self):
        """显示过滤后的路由"""
        # 清空现有显示
        for item in self.route_tree.get_children():
            self.route_tree.delete(item)

        # 显示过滤后的路由
        for route_index, route in self.filtered_routes:
            enabled = "✓" if self.route_vars[route_index].get() else "✗"
            values = (
                enabled,
                route['网络目标'],
                route['网络掩码'],
                route['网关'],
                route['接口'],
                route['跃点数'],
                route['IP版本']
            )
            self.route_tree.insert('', 'end', values=values, tags=(f'route_{route_index}',))

    def on_checkbox_click(self, event):
        """处理复选框点击事件"""
        # 获取点击的项目
        item = self.route_tree.identify('item', event.x, event.y)
        if not item:
            return

        # 获取点击的列
        column = self.route_tree.identify_column(event.x)
        if column != '#1':  # 只有第一列（启用列）可以点击
            return

        # 获取路由索引
        tags = self.route_tree.item(item)['tags']
        if not tags:
            return

        route_index = int(tags[0].split('_')[1])

        # 切换路由状态
        current_state = self.route_vars[route_index].get()
        new_state = not current_state
        self.route_vars[route_index].set(new_state)

        # 更新显示
        self.display_routes()

        # 在后台线程中执行路由操作
        threading.Thread(target=self.toggle_route, args=(route_index, new_state), daemon=True).start()

    def toggle_route(self, route_index: int, enable: bool):
        """启用或禁用路由"""
        try:
            route = self.routes[route_index]

            if enable:
                # 启用路由
                if route['IP版本'] == 'IPv4':
                    cmd = ['route', 'add', route['网络目标'], 'mask', route['网络掩码'],
                          route['网关']]
                    # 如果接口存在且有效，则添加接口参数
                    if route['接口'] and route['接口'].isdigit():
                        cmd.extend(['if', route['接口']])
                    # 添加跃点数参数，保持原有的跃点数值
                    self.log(f"跃点数值: {route['跃点数']}, 类型: {type(route['跃点数'])}, 是否为数字: {route['跃点数'].isdigit() if route['跃点数'] else False}")
                    if route['跃点数'] and route['跃点数'].isdigit():
                        cmd.extend(['metric', route['跃点数']])
                else:
                    cmd = ['netsh', 'interface', 'ipv6', 'add', 'route',
                          route['网络目标'], route['网关'], 'interface=' + route['接口']]
                    # 添加跃点数参数，保持原有的跃点数值
                    if route['跃点数'] and route['跃点数'].isdigit():
                        cmd.append('metric=' + route['跃点数'])
                action = "启用"
            else:
                # 禁用路由
                if route['IP版本'] == 'IPv4':
                    cmd = ['route', 'delete', route['网络目标'], 'mask', route['网络掩码'], route['网关']]
                else:
                    cmd = ['netsh', 'interface', 'ipv6', 'delete', 'route',
                          route['网络目标'], route['网关'], 'interface=' + route['接口']]
                action = "禁用"

            # 打印调试信息
            self.log(f"执行命令: {' '.join(cmd)}")

            result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)

            if result.returncode != 0:
                # 操作失败，恢复状态
                self.route_vars[route_index].set(not enable)
                self.root.after(0, self.display_routes)
                error_msg = result.stderr if result.stderr else result.stdout
                detailed_error = f"{action}路由失败:\n命令: {' '.join(cmd)}\n错误: {error_msg.strip()}"
                self.root.after(0, lambda: messagebox.showerror("错误", detailed_error))
            else:
                self.log(f"路由{action}成功: {route['网络目标']}")

                # 如果是禁用操作，保存到文件
                if not enable:
                    self.save_disabled_route(route)
                    self.update_disabled_routes_list()
                # 如果是启用操作，从禁用列表中移除
                else:
                    self.remove_disabled_route(route)
                    self.update_disabled_routes_list()

                # 刷新路由表显示
                self.root.after(0, self.display_routes)

        except Exception as e:
            # 操作失败，恢复状态
            self.route_vars[route_index].set(not enable)
            self.root.after(0, self.display_routes)
            detailed_error = f"路由操作异常:\n路由: {route['网络目标']}\n错误: {str(e)}"
            self.root.after(0, lambda: messagebox.showerror("错误", detailed_error))

    def refresh_routes(self):
        """刷新路由表"""
        threading.Thread(target=self._refresh_routes_thread, daemon=True).start()

    def _refresh_routes_thread(self):
        """在后台线程中刷新路由表"""
        try:
            # 清空接口索引缓存，确保获取最新的网络配置
            self.clear_interface_index_cache()
            self.load_routes()
            #self.root.after(0, lambda: messagebox.showinfo("成功", "路由表已刷新"))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("错误", f"刷新路由表失败: {str(e)}"))

    def _refresh_routes_and_set_enabled(self, enabled_route):
        """刷新路由表并确保指定的路由状态为启用"""
        threading.Thread(target=self._refresh_routes_and_set_enabled_thread, args=(enabled_route,), daemon=True).start()

    def _refresh_routes_and_set_enabled_thread(self, enabled_route):
        """在后台线程中刷新路由表并确保指定的路由状态为启用"""
        try:
            # 清空接口索引缓存，确保获取最新的网络配置
            self.clear_interface_index_cache()
            # 刷新路由表
            self.load_routes()

            # 查找并启用对应的路由
            enabled_route_key = self._get_route_key(enabled_route)
            for i, route in enumerate(self.routes):
                if i < len(self.route_vars):
                    route_key = self._get_route_key(route)
                    if route_key == enabled_route_key:
                        # 确保路由状态为启用
                        self.route_vars[i].set(True)
                        self.log(f"已设置路由状态为启用: {route['网络目标']}")
                        break

            # 更新显示
            self.root.after(0, self.display_routes)
            #self.root.after(0, lambda: messagebox.showinfo("成功", "路由表已刷新，路由已启用"))

        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("错误", f"刷新路由表失败: {str(e)}"))

    def create_disabled_routes_tab(self):
        """创建禁用路由列表标签页"""
        disabled_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(disabled_frame, text="禁用路由列表")

        # 禁用路由列表框架
        list_frame = ttk.LabelFrame(disabled_frame, text="已禁用的路由", padding="10")
        list_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 创建Treeview显示禁用路由
        columns = ('启用', '网络目标', '网络掩码', '网关', '接口', '跃点数', 'IP版本')
        self.disabled_route_tree = ttk.Treeview(list_frame, columns=columns, show='headings', height=20)

        # 设置列标题和宽度
        column_widths = {'启用': 50, '网络目标': 150, '网络掩码': 150, '网关': 150, '接口': 100, '跃点数': 80, 'IP版本': 80}
        for col in columns:
            self.disabled_route_tree.heading(col, text=col)
            self.disabled_route_tree.column(col, width=column_widths[col])

        # 滚动条
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.disabled_route_tree.yview)
        self.disabled_route_tree.configure(yscrollcommand=scrollbar.set)

        # 放置Treeview和滚动条
        self.disabled_route_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        # 绑定复选框点击事件
        self.disabled_route_tree.bind('<ButtonRelease-1>', self.on_disabled_checkbox_click)

        # 操作按钮框架
        button_frame = ttk.Frame(disabled_frame)
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(10, 0))

        # 清空列表按钮
        ttk.Button(button_frame, text="清空列表", command=self.clear_disabled_routes).grid(row=0, column=0, padx=(0, 10))

        # 全部启用按钮
        ttk.Button(button_frame, text="全部启用", command=self.enable_all_disabled_routes).grid(row=0, column=1, padx=(0, 10))

        # 刷新按钮
        ttk.Button(button_frame, text="刷新", command=self.update_disabled_routes_list).grid(row=0, column=2, padx=(0, 10))

        # 进度条框架
        progress_frame = ttk.Frame(disabled_frame)
        progress_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=(10, 0))

        # 进度条标签
        self.progress_label = ttk.Label(progress_frame, text="")
        self.progress_label.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 5))

        # 进度条
        self.progress_bar = ttk.Progressbar(progress_frame, mode='determinate', length=400)
        self.progress_bar.grid(row=1, column=0, sticky=(tk.W, tk.E))

        # 初始时隐藏进度条
        self.progress_bar.grid_remove()
        self.progress_label.grid_remove()

        # 配置网格权重
        disabled_frame.columnconfigure(0, weight=1)
        disabled_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        # 自动刷新禁用路由列表
        self.update_disabled_routes_list()

    def save_disabled_route(self, route):
        """保存禁用的路由到文件"""
        try:
            # 读取现有的禁用路由
            disabled_routes = []
            if os.path.exists(self.disabled_routes_file):
                with open(self.disabled_routes_file, 'r', encoding='utf-8') as f:
                    disabled_routes = json.load(f)

            # 检查是否已经存在
            route_key = self._get_route_key(route)
            for existing_route in disabled_routes:
                if self._get_route_key(existing_route) == route_key:
                    return  # 已存在，不重复添加

            # 添加新的禁用路由
            disabled_routes.append(route)

            # 保存到文件
            with open(self.disabled_routes_file, 'w', encoding='utf-8') as f:
                json.dump(disabled_routes, f, ensure_ascii=False, indent=2)

            self.log(f"已保存禁用路由到文件: {route['网络目标']}")

        except Exception as e:
            self.log(f"保存禁用路由失败: {str(e)}")

    def remove_disabled_route(self, route):
        """从禁用路由文件中移除路由"""
        try:
            if not os.path.exists(self.disabled_routes_file):
                return

            # 读取现有的禁用路由
            with open(self.disabled_routes_file, 'r', encoding='utf-8') as f:
                disabled_routes = json.load(f)

            # 移除指定的路由
            route_key = self._get_route_key(route)
            disabled_routes = [r for r in disabled_routes if self._get_route_key(r) != route_key]

            # 保存回文件
            with open(self.disabled_routes_file, 'w', encoding='utf-8') as f:
                json.dump(disabled_routes, f, ensure_ascii=False, indent=2)

            self.log(f"已从禁用列表移除路由: {route['网络目标']}")

        except Exception as e:
            self.log(f"移除禁用路由失败: {str(e)}")

    def load_disabled_routes(self):
        """从文件加载禁用的路由"""
        try:
            if os.path.exists(self.disabled_routes_file):
                with open(self.disabled_routes_file, 'r', encoding='utf-8') as f:
                    self.disabled_routes = json.load(f)
                self.log(f"已加载 {len(self.disabled_routes)} 个禁用路由")
            else:
                self.disabled_routes = []
        except Exception as e:
            self.log(f"加载禁用路由失败: {str(e)}")
            self.disabled_routes = []

        # 初始化禁用路由变量
        self.disabled_route_vars = [tk.BooleanVar(value=False) for _ in self.disabled_routes]

    def update_disabled_routes_list(self):
        """更新禁用路由列表显示"""
        # 重新加载禁用路由
        self.load_disabled_routes()

        # 清空现有显示
        for item in self.disabled_route_tree.get_children():
            self.disabled_route_tree.delete(item)

        # 显示禁用路由
        for i, route in enumerate(self.disabled_routes):
            enabled = "✓" if self.disabled_route_vars[i].get() else "✗"
            values = (
                enabled,
                route['网络目标'],
                route['网络掩码'],
                route['网关'],
                route['接口'],
                route['跃点数'],
                route['IP版本']
            )
            self.disabled_route_tree.insert('', 'end', values=values, tags=(f'disabled_{i}',))

    def on_disabled_checkbox_click(self, event):
        """处理禁用路由列表中的复选框点击事件"""
        # 获取点击的项目
        item = self.disabled_route_tree.identify('item', event.x, event.y)
        if not item:
            return

        # 获取点击的列
        column = self.disabled_route_tree.identify_column(event.x)
        if column != '#1':  # 只有第一列（启用列）可以点击
            return

        # 获取路由索引
        tags = self.disabled_route_tree.item(item)['tags']
        if not tags:
            return

        route_index = int(tags[0].split('_')[1])

        # 切换路由状态
        current_state = self.disabled_route_vars[route_index].get()
        new_state = not current_state
        self.disabled_route_vars[route_index].set(new_state)

        # 更新显示
        self.update_disabled_routes_list()

        # 如果勾选（启用），则重新启用路由并从禁用列表中移除
        if new_state:
            route = self.disabled_routes[route_index]
            threading.Thread(target=self.enable_disabled_route, args=(route_index, route), daemon=True).start()

    def enable_disabled_route(self, route_index, route):
        """重新启用禁用的路由"""
        try:
            # 启用路由
            if route['IP版本'] == 'IPv4':
                cmd = ['route', 'add', route['网络目标'], 'mask', route['网络掩码'],
                      route['网关']]
                # 如果接口存在且有效，则添加接口参数
                if route['接口'] and route['接口'] not in ['', '在链路上']:
                    # 获取接口索引
                    interface_index = self._get_interface_index(route['接口'])
                    if interface_index is not None:
                        cmd.extend(['if', str(interface_index)])
                        self.log(f"使用接口索引: {interface_index} 对应IP: {route['接口']}")
                    else:
                        self.log(f"警告: 接口 {route['接口']} 不存在，将使用系统自动选择的接口")
                # 添加跃点数参数，保持原有的跃点数值
                metric_str = str(route['跃点数']) if route['跃点数'] is not None else ''
                self.log(f"禁用列表跃点数值: {route['跃点数']}, 类型: {type(route['跃点数'])}, 是否为数字: {metric_str.isdigit() if metric_str else False}")
                if metric_str and metric_str.isdigit():
                    cmd.extend(['metric', metric_str])
            else:
                cmd = ['netsh', 'interface', 'ipv6', 'add', 'route',
                      route['网络目标'], route['网关'], 'interface=' + route['接口']]
                # 添加跃点数参数，保持原有的跃点数值
                metric_str = str(route['跃点数']) if route['跃点数'] is not None else ''
                if metric_str and metric_str.isdigit():
                    cmd.append('metric=' + metric_str)

            # 打印调试信息
            self.log(f"执行命令: {' '.join(cmd)}")

            result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)

            if result.returncode != 0:
                # 操作失败，恢复状态
                self.disabled_route_vars[route_index].set(False)
                self.root.after(0, self.update_disabled_routes_list)
                error_msg = result.stderr if result.stderr else result.stdout
                detailed_error = f"启用路由失败:\n命令: {' '.join(cmd)}\n错误: {error_msg.strip()}"
                self.root.after(0, lambda: messagebox.showerror("错误", detailed_error))
            else:
                self.log(f"路由启用成功: {route['网络目标']}")

                # 从禁用列表中移除
                self.remove_disabled_route(route)
                self.root.after(0, self.update_disabled_routes_list)

                # 刷新主路由表，并确保新启用的路由状态正确
                self.root.after(0, self._refresh_routes_and_set_enabled, route)

        except Exception as e:
            # 操作失败，恢复状态
            self.disabled_route_vars[route_index].set(False)
            self.root.after(0, self.update_disabled_routes_list)
            detailed_error = f"路由操作异常:\n路由: {route['网络目标']}\n错误: {str(e)}"
            self.root.after(0, lambda: messagebox.showerror("错误", detailed_error))

    def clear_disabled_routes(self):
        """清空禁用路由列表"""
        if messagebox.askyesno("确认", "确定要清空禁用路由列表吗？\n这不会影响实际的路由状态。"):
            try:
                # 删除文件
                if os.path.exists(self.disabled_routes_file):
                    os.remove(self.disabled_routes_file)

                # 清空内存中的列表
                self.disabled_routes = []
                self.disabled_route_vars = []

                # 更新显示
                self.update_disabled_routes_list()

                messagebox.showinfo("成功", "禁用路由列表已清空")

            except Exception as e:
                messagebox.showerror("错误", f"清空禁用路由列表失败: {str(e)}")

    def disable_filtered_routes(self):
        """禁用所有过滤后的路由（跳过白名单中的路由）"""
        # 获取当前显示的所有路由
        visible_routes = []
        for item in self.route_tree.get_children():
            values = self.route_tree.item(item)['values']
            if values and len(values) >= 7:
                route = {
                    '网络目标': values[1],
                    '网络掩码': values[2],
                    '网关': values[3],
                    '接口': values[4],
                    '跃点数': values[5],
                    'IP版本': values[6]
                }
                visible_routes.append(route)

        if not visible_routes:
            messagebox.showinfo("提示", "当前没有显示的路由可禁用")
            return

        # 过滤掉白名单中的路由
        routes_to_disable = []
        whitelisted_routes = []

        for route in visible_routes:
            if self.is_route_in_whitelist(route):
                whitelisted_routes.append(route)
            else:
                routes_to_disable.append(route)

        if not routes_to_disable:
            messagebox.showinfo("提示", "所有显示的路由都在白名单中，无需禁用")
            return

        # 显示确认对话框，包含白名单信息
        confirm_msg = f"确定要禁用当前显示的 {len(routes_to_disable)} 个路由吗？"
        if whitelisted_routes:
            confirm_msg += f"\n\n{len(whitelisted_routes)} 个白名单路由将被跳过："
            for i, route in enumerate(whitelisted_routes[:5]):  # 最多显示5个
                confirm_msg += f"\n- {route['网络目标']}"
            if len(whitelisted_routes) > 5:
                confirm_msg += f"\n- ... 还有 {len(whitelisted_routes) - 5} 个路由"

        if messagebox.askyesno("确认", confirm_msg):
            # 显示进度条
            self.show_progress(f"正在禁用路由 (0/{len(routes_to_disable)})", len(routes_to_disable))

            disabled_count = 0
            failed_routes = []

            for i, route in enumerate(routes_to_disable):
                try:
                    # 更新进度条
                    progress_text = f"正在禁用路由 ({i+1}/{len(routes_to_disable)}): {route['网络目标']}"
                    self.update_progress(i+1, progress_text)

                    # 禁用路由
                    if route['IP版本'] == 'IPv4':
                        cmd = ['route', 'delete', route['网络目标']]
                        if route['网络掩码'] and route['网络掩码'] != '255.255.255.255':
                            cmd.extend(['mask', route['网络掩码']])
                    else:
                        cmd = ['netsh', 'interface', 'ipv6', 'delete', 'route',
                              route['网络目标'], route['网关'], 'interface=' + route['接口']]

                    result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)

                    if result.returncode == 0:
                        # 保存到禁用列表
                        self.save_disabled_route(route)
                        disabled_count += 1
                        self.log(f"已禁用路由: {route['网络目标']}")
                    else:
                        error_msg = result.stderr.strip() if result.stderr else result.stdout.strip()
                        failed_routes.append(f"{route['网络目标']}: {error_msg}")
                        self.log(f"禁用路由失败: {route['网络目标']}, 错误: {error_msg}")

                except Exception as e:
                    failed_routes.append(f"{route['网络目标']}: {str(e)}")
                    self.log(f"禁用路由异常: {route['网络目标']}, 错误: {str(e)}")

            # 隐藏进度条
            self.hide_progress()

            # 显示完成消息
            result_msg = f"已成功禁用 {disabled_count} 个路由"
            if whitelisted_routes:
                result_msg += f"，跳过了 {len(whitelisted_routes)} 个白名单路由"

            if failed_routes:
                result_msg += f"\n\n失败 {len(failed_routes)} 个路由：\n" + "\n".join(failed_routes[:3])
                if len(failed_routes) > 3:
                    result_msg += f"\n... 还有 {len(failed_routes) - 3} 个失败的路由"
                messagebox.showwarning("部分成功", result_msg)
            else:
                messagebox.showinfo("完成", result_msg)

            # 消息框关闭后刷新显示
            self.root.after(0, self.refresh_routes)
            self.root.after(0, self.update_disabled_routes_list)

    def create_whitelist_tab(self):
        """创建白名单配置标签页"""
        whitelist_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(whitelist_frame, text="白名单配置")

        # 白名单列表框架
        list_frame = ttk.LabelFrame(whitelist_frame, text="白名单路由", padding="10")
        list_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 创建Treeview显示白名单路由
        columns = ('网络目标', '网络掩码', 'IP版本')
        self.whitelist_tree = ttk.Treeview(list_frame, columns=columns, show='headings', height=15)

        # 设置列标题和宽度
        column_widths = {'网络目标': 200, '网络掩码': 200, 'IP版本': 100}
        for col in columns:
            self.whitelist_tree.heading(col, text=col)
            self.whitelist_tree.column(col, width=column_widths[col])

        # 滚动条
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.whitelist_tree.yview)
        self.whitelist_tree.configure(yscrollcommand=scrollbar.set)

        # 放置Treeview和滚动条
        self.whitelist_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        # 配置列表框架的网格权重
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        # 绑定双击事件
        self.whitelist_tree.bind('<Double-1>', self.on_whitelist_double_click)

        # 绑定标签页切换事件
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed)

        # 添加路由框架
        add_frame = ttk.LabelFrame(whitelist_frame, text="添加路由到白名单", padding="10")
        add_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(10, 0))

        # 网络目标输入
        ttk.Label(add_frame, text="网络目标:").grid(row=0, column=0, padx=(0, 5), sticky=tk.W)
        self.whitelist_target_var = tk.StringVar()
        ttk.Entry(add_frame, textvariable=self.whitelist_target_var, width=20).grid(row=0, column=1, padx=(0, 10))

        # 网络掩码输入
        ttk.Label(add_frame, text="网络掩码:").grid(row=0, column=2, padx=(0, 5), sticky=tk.W)
        self.whitelist_mask_var = tk.StringVar(value="255.255.255.255")
        ttk.Entry(add_frame, textvariable=self.whitelist_mask_var, width=15).grid(row=0, column=3, padx=(0, 10))

        # IP版本选择
        ttk.Label(add_frame, text="IP版本:").grid(row=0, column=4, padx=(0, 5), sticky=tk.W)
        self.whitelist_ipversion_var = tk.StringVar(value="IPv4")
        ttk.Combobox(add_frame, textvariable=self.whitelist_ipversion_var,
                    values=["IPv4", "IPv6"], width=8).grid(row=0, column=5, padx=(0, 10))

        # 添加按钮
        ttk.Button(add_frame, text="添加到白名单", command=self.add_to_whitelist).grid(row=0, column=6, padx=(10, 0))

        # 操作按钮框架
        button_frame = ttk.Frame(whitelist_frame)
        button_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=(10, 0))

        # 从当前路由添加按钮
        ttk.Button(button_frame, text="从当前路由添加", command=self.add_current_routes_to_whitelist).grid(row=0, column=0, padx=(0, 10))

        # 删除选中按钮
        ttk.Button(button_frame, text="删除选中", command=self.remove_selected_whitelist).grid(row=0, column=1, padx=(0, 10))

        # 清空白名单按钮
        ttk.Button(button_frame, text="清空白名单", command=self.clear_whitelist).grid(row=0, column=2, padx=(0, 10))

        # 刷新按钮
        ttk.Button(button_frame, text="刷新", command=self.update_whitelist_display).grid(row=0, column=3, padx=(0, 10))

        # 配置网格权重
        whitelist_frame.columnconfigure(0, weight=1)
        whitelist_frame.rowconfigure(0, weight=1)  # 列表框架占用主要空间
        whitelist_frame.rowconfigure(1, weight=0)   # 添加框架不扩展
        whitelist_frame.rowconfigure(2, weight=0)   # 按钮框架不扩展

        # 初始显示白名单
        self.update_whitelist_display()

    def load_whitelist_routes(self):
        """从文件加载白名单路由"""
        try:
            if os.path.exists(self.whitelist_file):
                with open(self.whitelist_file, 'r', encoding='utf-8') as f:
                    self.whitelist_routes = json.load(f)
                self.log(f"已加载 {len(self.whitelist_routes)} 个白名单路由")
            else:
                self.whitelist_routes = []
        except Exception as e:
            self.log(f"加载白名单路由失败: {str(e)}")
            self.whitelist_routes = []

    def save_whitelist_routes(self):
        """保存白名单路由到文件"""
        try:
            with open(self.whitelist_file, 'w', encoding='utf-8') as f:
                json.dump(self.whitelist_routes, f, ensure_ascii=False, indent=2)
            self.log(f"已保存 {len(self.whitelist_routes)} 个白名单路由到文件")
        except Exception as e:
            self.log(f"保存白名单路由失败: {str(e)}")

    def update_whitelist_display(self):
        """更新白名单列表显示"""
        # 清空现有显示
        for item in self.whitelist_tree.get_children():
            self.whitelist_tree.delete(item)

        # 显示白名单路由
        for route in self.whitelist_routes:
            values = (
                route['网络目标'],
                route['网络掩码'],
                route['IP版本']
            )
            self.whitelist_tree.insert('', 'end', values=values)

    def add_to_whitelist(self):
        """添加路由到白名单"""
        target = self.whitelist_target_var.get().strip()
        mask = self.whitelist_mask_var.get().strip()
        ip_version = self.whitelist_ipversion_var.get()

        if not target:
            messagebox.showwarning("警告", "请输入网络目标")
            return

        # 验证IP地址格式
        try:
            if ip_version == "IPv4":
                ipaddress.IPv4Address(target.split('/')[0])
                if mask and mask != "255.255.255.255":
                    ipaddress.IPv4Address(mask)
            else:
                ipaddress.IPv6Address(target.split('/')[0])
        except Exception:
            messagebox.showwarning("警告", f"无效的{ip_version}地址格式")
            return

        # 创建路由对象（只包含网络目标、网络掩码和IP版本）
        route = {
            '网络目标': target,
            '网络掩码': mask if mask else "255.255.255.255",
            'IP版本': ip_version
        }

        # 检查是否已存在（只比较网络目标和网络掩码）
        route_key = self._get_whitelist_key(route)
        for existing_route in self.whitelist_routes:
            if self._get_whitelist_key(existing_route) == route_key:
                messagebox.showinfo("提示", "该路由已存在于白名单中")
                return

        # 添加到白名单
        self.whitelist_routes.append(route)
        self.save_whitelist_routes()
        self.update_whitelist_display()

        # 清空输入框
        self.whitelist_target_var.set("")
        self.whitelist_mask_var.set("255.255.255.255")

        messagebox.showinfo("成功", "路由已添加到白名单")

    def add_current_routes_to_whitelist(self):
        """将当前选中的路由添加到白名单"""
        selected_items = self.route_tree.selection()
        if not selected_items:
            messagebox.showinfo("提示", "请先在路由表中选择要添加到白名单的路由")
            return

        added_count = 0
        for item in selected_items:
            values = self.route_tree.item(item)['values']
            if values and len(values) >= 7:
                # 只提取网络目标、网络掩码和IP版本
                route = {
                    '网络目标': values[1],
                    '网络掩码': values[2],
                    'IP版本': values[6]
                }

                # 检查是否已存在（只比较网络目标和网络掩码）
                route_key = self._get_whitelist_key(route)
                exists = False
                for existing_route in self.whitelist_routes:
                    if self._get_whitelist_key(existing_route) == route_key:
                        exists = True
                        break

                if not exists:
                    self.whitelist_routes.append(route)
                    added_count += 1

        if added_count > 0:
            self.save_whitelist_routes()
            self.update_whitelist_display()
            messagebox.showinfo("成功", f"已添加 {added_count} 个路由到白名单")
        else:
            messagebox.showinfo("提示", "选中的路由已全部存在于白名单中")

    def remove_selected_whitelist(self):
        """删除选中的白名单路由"""
        selected_items = self.whitelist_tree.selection()
        if not selected_items:
            messagebox.showinfo("提示", "请选择要删除的白名单路由")
            return

        if messagebox.askyesno("确认", f"确定要删除选中的 {len(selected_items)} 个白名单路由吗？"):
            # 获取要删除的路由索引
            indices_to_remove = []
            for item in selected_items:
                index = self.whitelist_tree.index(item)
                indices_to_remove.append(index)

            # 从大到小排序，避免索引变化问题
            indices_to_remove.sort(reverse=True)

            # 删除路由
            for index in indices_to_remove:
                if index < len(self.whitelist_routes):
                    self.whitelist_routes.pop(index)

            self.save_whitelist_routes()
            self.update_whitelist_display()
            messagebox.showinfo("成功", f"已删除 {len(selected_items)} 个白名单路由")

    def clear_whitelist(self):
        """清空白名单"""
        if not self.whitelist_routes:
            messagebox.showinfo("提示", "白名单已为空")
            return

        if messagebox.askyesno("确认", "确定要清空白名单吗？"):
            self.whitelist_routes = []
            self.save_whitelist_routes()
            self.update_whitelist_display()
            messagebox.showinfo("成功", "白名单已清空")

    def on_whitelist_double_click(self, event):
        """处理白名单列表双击事件"""
        item = self.whitelist_tree.identify('item', event.x, event.y)
        if item:
            values = self.whitelist_tree.item(item)['values']
            if values and len(values) >= 3:
                # 填充到输入框
                self.whitelist_target_var.set(values[0])
                self.whitelist_mask_var.set(values[1])
                self.whitelist_ipversion_var.set(values[2])

    def is_route_in_whitelist(self, route):
        """检查路由是否在白名单中（只匹配网络目标和网络掩码）"""
        route_key = self._get_whitelist_key(route)
        for whitelist_route in self.whitelist_routes:
            if self._get_whitelist_key(whitelist_route) == route_key:
                return True
        return False

    def on_tab_changed(self, event):
        """处理标签页切换事件"""
        current_tab = self.notebook.select()
        tab_text = self.notebook.tab(current_tab, "text")

        if tab_text == "白名单配置":
            # 切换到白名单标签页时自动刷新显示
            self.update_whitelist_display()

    def enable_all_disabled_routes(self):
        """启用禁用列表中的所有路由"""
        if not self.disabled_routes:
            messagebox.showinfo("提示", "禁用列表中没有路由可启用")
            return

        if messagebox.askyesno("确认", f"确定要启用禁用列表中的 {len(self.disabled_routes)} 个路由吗？"):
            # 显示进度条
            self.show_progress(f"正在启用路由 (0/{len(self.disabled_routes)})", len(self.disabled_routes))

            enabled_count = 0
            failed_routes = []

            for i, route in enumerate(self.disabled_routes):
                try:
                    # 更新进度条
                    progress_text = f"正在启用路由 ({i+1}/{len(self.disabled_routes)}): {route['网络目标']}"
                    self.update_progress(i+1, progress_text)

                    # 启用路由
                    if route['IP版本'] == 'IPv4':
                        cmd = ['route', 'add', route['网络目标'], 'mask', route['网络掩码'],
                              route['网关']]
                        # 如果接口存在且有效，则添加接口参数
                        if route['接口'] and route['接口'] not in ['', '在链路上']:
                            # 获取接口索引
                            interface_index = self._get_interface_index(route['接口'])
                            if interface_index is not None:
                                cmd.extend(['if', str(interface_index)])
                                self.log(f"使用接口索引: {interface_index} 对应IP: {route['接口']}")
                            else:
                                self.log(f"警告: 接口 {route['接口']} 不存在，将使用系统自动选择的接口")
                        # 添加跃点数参数，保持原有的跃点数值
                        metric_str = str(route['跃点数']) if route['跃点数'] is not None else ''
                        if metric_str and metric_str.isdigit():
                            cmd.extend(['metric', metric_str])
                    else:
                        cmd = ['netsh', 'interface', 'ipv6', 'add', 'route',
                              route['网络目标'], route['网关'], 'interface=' + route['接口']]
                        # 添加跃点数参数，保持原有的跃点数值
                        metric_str = str(route['跃点数']) if route['跃点数'] is not None else ''
                        if metric_str and metric_str.isdigit():
                            cmd.append('metric=' + metric_str)

                    result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW)

                    if result.returncode == 0:
                        # 从禁用列表中移除
                        self.remove_disabled_route(route)
                        enabled_count += 1
                        self.log(f"已启用路由: {route['网络目标']}")
                    else:
                        failed_routes.append(f"{route['网络目标']}: {result.stderr.strip() if result.stderr else result.stdout.strip()}")

                except Exception as e:
                    failed_routes.append(f"{route['网络目标']}: {str(e)}")

            # 隐藏进度条
            self.hide_progress()

            # 显示结果
            if failed_routes:
                error_msg = f"成功启用 {enabled_count} 个路由\n失败 {len(failed_routes)} 个路由:\n\n" + "\n".join(failed_routes[:5])
                if len(failed_routes) > 5:
                    error_msg += f"\n... 还有 {len(failed_routes) - 5} 个失败的路由"
                messagebox.showwarning("部分成功", error_msg)
            else:
                messagebox.showinfo("完成", f"已成功启用 {enabled_count} 个路由")

            # 消息框关闭后刷新显示
            self.root.after(0, self.refresh_routes)
            self.root.after(0, self.update_disabled_routes_list)

    def _get_app_data_dir(self):
        """获取应用数据目录"""
        try:
            if sys.platform == 'win32':
                # Windows: 使用 LOCALAPPDATA 环境变量
                app_data = os.environ.get('LOCALAPPDATA')
                if not app_data:
                    # 如果环境变量不存在，使用用户目录下的 AppData\Local
                    app_data = os.path.join(Path.home(), 'AppData', 'Local')
            elif sys.platform == 'darwin':
                # macOS: 使用 ~/Library/Application Support
                app_data = os.path.join(Path.home(), 'Library', 'Application Support')
            else:
                # Linux: 使用 ~/.local/share 或 XDG_DATA_HOME
                app_data = os.environ.get('XDG_DATA_HOME', os.path.join(Path.home(), '.local', 'share'))

            # 创建应用专属目录
            app_dir = os.path.join(app_data, 'VPNRouteManager')
            os.makedirs(app_dir, exist_ok=True)

            return app_dir
        except Exception as e:
            # 如果获取失败，回退到用户主目录
            fallback_dir = os.path.join(Path.home(), '.vpn_route_manager')
            os.makedirs(fallback_dir, exist_ok=True)
            return fallback_dir

    def _setup_logging(self):
        """设置日志记录配置"""
        try:
            # 配置日志格式
            logging.basicConfig(
                level=logging.INFO,
                format='%(asctime)s - %(levelname)s - %(message)s',
                handlers=[
                    logging.FileHandler(self.log_file, encoding='utf-8'),
                    logging.StreamHandler()
                ]
            )
            self.logger = logging.getLogger(__name__)
            self.log("VPN Route Manager 启动，日志文件: {}".format(self.log_file))
        except Exception as e:
            # 如果日志设置失败，至少保证控制台输出正常
            print(f"日志设置失败: {str(e)}")

    def log(self, message):
        """记录日志到文件和控制台"""
        try:
            if hasattr(self, 'logger'):
                self.logger.info(message)
            else:
                # 如果logger未初始化，直接打印到控制台
                print(message)
        except Exception as e:
            # 如果日志记录失败，回退到标准print
            print(message)
            print(f"日志记录失败: {str(e)}")

if __name__ == "__main__":
    root = tk.Tk()
    app = VPNRouteManager(root)
    root.mainloop()