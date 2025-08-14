import tkinter as tk
from tkinter import ttk, messagebox
import subprocess
import re
import threading
import ipaddress
import json
import os
from typing import List, Dict, Tuple

class VPNRouteManager:
    def __init__(self, root):
        self.root = root
        self.root.title("Windows 路由管理器")
        self.root.geometry("1000x700")
        
        # 存储路由信息
        self.routes = []
        self.filtered_routes = []
        self.route_vars = []
        self.disabled_routes = []  # 存储禁用的路由
        self.disabled_route_vars = []  # 存储禁用路由的复选框变量
        
        # 禁用路由配置文件路径
        self.disabled_routes_file = "disabled_routes.json"
        
        # 创建界面
        self.create_widgets()
        
        # 加载禁用的路由
        self.load_disabled_routes()
        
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
    
    def _get_interface_index(self, interface_ip):
        """获取指定接口IP地址的接口索引"""
        try:
            # 获取网络接口信息
            result = subprocess.run(['ipconfig', '/all'], capture_output=True, text=True, encoding='gbk', errors='replace')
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
                            print(f"找到适配器: {adapter_name}")
                            return self._get_index_from_adapter_name(adapter_name)
            
            return None
        except Exception as e:
            print(f"获取接口索引时出错: {str(e)}")
            return None
    
    def _get_index_from_adapter_name(self, adapter_name):
        """从适配器名称获取接口索引"""
        try:
            # 使用正确的netsh命令获取接口索引，尝试不同的编码
            for encoding in ['gbk', 'utf-8', 'cp936']:
                try:
                    result = subprocess.run(['netsh', 'interface', 'ipv4', 'show', 'interfaces'], capture_output=True, text=True, encoding=encoding, errors='replace')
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
                                    print(f"成功匹配: 适配器'{adapter_name}' -> 接口索引{idx} (使用{encoding}编码)")
                                    return idx
                                except ValueError:
                                    continue
                except Exception:
                    continue
            
            # 如果所有编码都失败，尝试使用二进制模式
            try:
                result = subprocess.run(['netsh', 'interface', 'ipv4', 'show', 'interfaces'], capture_output=True)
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
                                print(f"成功匹配: 适配器'{adapter_name}' -> 接口索引{idx} (使用二进制模式)")
                                return idx
                            except ValueError:
                                continue
            except Exception as e:
                print(f"二进制模式也失败: {str(e)}")
            
            print(f"未找到适配器 {adapter_name} 对应的接口索引")
            return None
        except Exception as e:
            print(f"从适配器名称获取索引时出错: {str(e)}")
            return None
    
    def get_routes(self, ip_version: str) -> List[Dict]:
        """获取指定IP版本的路由表"""
        routes = []
        
        try:
            if ip_version == 'IPv4':
                # 执行route print命令获取IPv4路由
                result = subprocess.run(['route', 'print'], capture_output=True, text=True, encoding='gbk', errors='replace')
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
                result = subprocess.run(['netsh', 'interface', 'ipv6', 'show', 'route'], 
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
                    print(f"跃点数值: {route['跃点数']}, 类型: {type(route['跃点数'])}, 是否为数字: {route['跃点数'].isdigit() if route['跃点数'] else False}")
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
            print(f"执行命令: {' '.join(cmd)}")
            
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace')
            
            if result.returncode != 0:
                # 操作失败，恢复状态
                self.route_vars[route_index].set(not enable)
                self.root.after(0, self.display_routes)
                error_msg = result.stderr if result.stderr else result.stdout
                detailed_error = f"{action}路由失败:\n命令: {' '.join(cmd)}\n错误: {error_msg.strip()}"
                self.root.after(0, lambda: messagebox.showerror("错误", detailed_error))
            else:
                print(f"路由{action}成功: {route['网络目标']}")
                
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
            self.load_routes()
            self.root.after(0, lambda: messagebox.showinfo("成功", "路由表已刷新"))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("错误", f"刷新路由表失败: {str(e)}"))
    
    def _refresh_routes_and_set_enabled(self, enabled_route):
        """刷新路由表并确保指定的路由状态为启用"""
        threading.Thread(target=self._refresh_routes_and_set_enabled_thread, args=(enabled_route,), daemon=True).start()
    
    def _refresh_routes_and_set_enabled_thread(self, enabled_route):
        """在后台线程中刷新路由表并确保指定的路由状态为启用"""
        try:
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
                        print(f"已设置路由状态为启用: {route['网络目标']}")
                        break
            
            # 更新显示
            self.root.after(0, self.display_routes)
            self.root.after(0, lambda: messagebox.showinfo("成功", "路由表已刷新，路由已启用"))
            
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
                
            print(f"已保存禁用路由到文件: {route['网络目标']}")
            
        except Exception as e:
            print(f"保存禁用路由失败: {str(e)}")
    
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
                
            print(f"已从禁用列表移除路由: {route['网络目标']}")
            
        except Exception as e:
            print(f"移除禁用路由失败: {str(e)}")
    
    def load_disabled_routes(self):
        """从文件加载禁用的路由"""
        try:
            if os.path.exists(self.disabled_routes_file):
                with open(self.disabled_routes_file, 'r', encoding='utf-8') as f:
                    self.disabled_routes = json.load(f)
                print(f"已加载 {len(self.disabled_routes)} 个禁用路由")
            else:
                self.disabled_routes = []
        except Exception as e:
            print(f"加载禁用路由失败: {str(e)}")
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
                        print(f"使用接口索引: {interface_index} 对应IP: {route['接口']}")
                    else:
                        print(f"警告: 接口 {route['接口']} 不存在，将使用系统自动选择的接口")
                # 添加跃点数参数，保持原有的跃点数值
                metric_str = str(route['跃点数']) if route['跃点数'] is not None else ''
                print(f"禁用列表跃点数值: {route['跃点数']}, 类型: {type(route['跃点数'])}, 是否为数字: {metric_str.isdigit() if metric_str else False}")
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
            print(f"执行命令: {' '.join(cmd)}")
            
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace')
            
            if result.returncode != 0:
                # 操作失败，恢复状态
                self.disabled_route_vars[route_index].set(False)
                self.root.after(0, self.update_disabled_routes_list)
                error_msg = result.stderr if result.stderr else result.stdout
                detailed_error = f"启用路由失败:\n命令: {' '.join(cmd)}\n错误: {error_msg.strip()}"
                self.root.after(0, lambda: messagebox.showerror("错误", detailed_error))
            else:
                print(f"路由启用成功: {route['网络目标']}")
                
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
        """禁用所有过滤后的路由"""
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
        
        if messagebox.askyesno("确认", f"确定要禁用当前显示的 {len(visible_routes)} 个路由吗？"):
            disabled_count = 0
            for route in visible_routes:
                try:
                    # 禁用路由
                    if route['IP版本'] == 'IPv4':
                        cmd = ['route', 'delete', route['网络目标']]
                        if route['网络掩码'] and route['网络掩码'] != '255.255.255.255':
                            cmd.extend(['mask', route['网络掩码']])
                    else:
                        cmd = ['netsh', 'interface', 'ipv6', 'delete', 'route', 
                              route['网络目标'], route['网关'], 'interface=' + route['接口']]
                    
                    result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace')
                    
                    if result.returncode == 0:
                        # 保存到禁用列表
                        self.save_disabled_route(route)
                        disabled_count += 1
                        print(f"已禁用路由: {route['网络目标']}")
                    else:
                        print(f"禁用路由失败: {route['网络目标']}, 错误: {result.stderr.strip() if result.stderr else result.stdout.strip()}")
                        
                except Exception as e:
                    print(f"禁用路由异常: {route['网络目标']}, 错误: {str(e)}")
            
            # 刷新显示
            self.root.after(0, self.refresh_routes)
            self.root.after(0, self.update_disabled_routes_list)
            
            messagebox.showinfo("完成", f"已成功禁用 {disabled_count} 个路由")
    
    def enable_all_disabled_routes(self):
        """启用禁用列表中的所有路由"""
        if not self.disabled_routes:
            messagebox.showinfo("提示", "禁用列表中没有路由可启用")
            return
        
        if messagebox.askyesno("确认", f"确定要启用禁用列表中的 {len(self.disabled_routes)} 个路由吗？"):
            enabled_count = 0
            failed_routes = []
            
            for i, route in enumerate(self.disabled_routes):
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
                                print(f"使用接口索引: {interface_index} 对应IP: {route['接口']}")
                            else:
                                print(f"警告: 接口 {route['接口']} 不存在，将使用系统自动选择的接口")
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
                    
                    result = subprocess.run(cmd, capture_output=True, text=True, encoding='gbk', errors='replace')
                    
                    if result.returncode == 0:
                        # 从禁用列表中移除
                        self.remove_disabled_route(route)
                        enabled_count += 1
                        print(f"已启用路由: {route['网络目标']}")
                    else:
                        failed_routes.append(f"{route['网络目标']}: {result.stderr.strip() if result.stderr else result.stdout.strip()}")
                        
                except Exception as e:
                    failed_routes.append(f"{route['网络目标']}: {str(e)}")
            
            # 刷新显示
            self.root.after(0, self.refresh_routes)
            self.root.after(0, self.update_disabled_routes_list)
            
            # 显示结果
            if failed_routes:
                error_msg = f"成功启用 {enabled_count} 个路由\n失败 {len(failed_routes)} 个路由:\n\n" + "\n".join(failed_routes[:5])
                if len(failed_routes) > 5:
                    error_msg += f"\n... 还有 {len(failed_routes) - 5} 个失败的路由"
                messagebox.showwarning("部分成功", error_msg)
            else:
                messagebox.showinfo("完成", f"已成功启用 {enabled_count} 个路由")

if __name__ == "__main__":
    root = tk.Tk()
    app = VPNRouteManager(root)
    root.mainloop()