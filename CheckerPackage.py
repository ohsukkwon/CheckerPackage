# -*- coding: utf-8 -*-
import subprocess
import sys
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from datetime import datetime
import threading
from tkinterdnd2 import DND_FILES, TkinterDnD


def run_adb_command(command):
    """ADB 명령어를 실행하고 결과를 반환합니다."""
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout"
    except Exception as e:
        return -1, "", str(e)


def check_device_connected(serial_number):
    """지정된 시리얼 번호의 디바이스가 연결되어 있는지 확인합니다."""
    command = "adb devices"
    returncode, stdout, stderr = run_adb_command(command)

    if returncode != 0:
        return False

    devices = stdout.split('\n')
    for device in devices:
        if serial_number in device and 'device' in device:
            return True

    return False


def get_connected_devices():
    """연결된 디바이스 목록을 반환합니다."""
    command = "adb devices"
    returncode, stdout, stderr = run_adb_command(command)

    devices = []
    if returncode == 0:
        lines = stdout.split('\n')
        for line in lines[1:]:  # 첫 번째 라인은 "List of devices attached" 이므로 제외
            if line.strip() and 'device' in line:
                parts = line.split('\t')
                if len(parts) >= 2:
                    devices.append(parts[0])

    return devices


def check_package_installed(serial_number, package_name):
    """패키지가 설치되어 있는지 확인합니다."""
    check_command = f"adb -s {serial_number} shell \"pm list packages|grep -iE '{package_name}$'\""
    returncode, stdout, stderr = run_adb_command(check_command)

    if returncode == 0 and f"package:{package_name}" in stdout:
        return True
    return False


def check_package_enabled(serial_number, package_name):
    """패키지가 활성화 상태인지 확인합니다."""
    check_command = f"adb -s {serial_number} shell \"pm list packages -d|grep -iE '{package_name}$'\""
    returncode, stdout, stderr = run_adb_command(check_command)

    if returncode == 0 and f"package:{package_name}" in stdout:
        return False

    if check_package_installed(serial_number, package_name):
        return True

    return False


def read_package_list(file_path):
    """패키지 리스트 파일을 읽어서 리스트로 반환합니다."""
    if not os.path.exists(file_path):
        return []

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            packages = [line.strip() for line in f.readlines() if line.strip()]
        return packages
    except Exception as e:
        return []


def uninstall_package(serial_number, package_name):
    """패키지를 삭제하고 결과를 확인합니다."""
    if not check_package_installed(serial_number, package_name):
        return "fail(already)"

    uninstall_command = f"adb -s {serial_number} uninstall {package_name}"
    returncode, stdout, stderr = run_adb_command(uninstall_command)

    check_command = f"adb -s {serial_number} shell \"pm list packages|grep -iE '{package_name}$'\""
    check_returncode, check_stdout, check_stderr = run_adb_command(check_command)

    if check_returncode != 0 or package_name not in check_stdout:
        return "success"
    else:
        return "fail"


def disable_package(serial_number, package_name):
    """패키지를 비활성화하고 결과를 확인합니다."""
    if not check_package_installed(serial_number, package_name):
        return "fail(already)"

    if not check_package_enabled(serial_number, package_name):
        return "fail(already)"

    disable_command = f"adb -s {serial_number} shell pm disable-user {package_name}"
    returncode, stdout, stderr = run_adb_command(disable_command)

    check_command = f"adb -s {serial_number} shell \"pm list packages -d|grep -iE '{package_name}$'\""
    check_returncode, check_stdout, check_stderr = run_adb_command(check_command)

    if check_returncode == 0 and package_name in check_stdout:
        return "success"
    else:
        return "fail"


def enable_package(serial_number, package_name):
    """패키지를 기본 상태로 복원합니다."""
    if not check_package_installed(serial_number, package_name):
        return "fail(not_installed)"

    enable_command = f"adb -s {serial_number} shell pm default-state {package_name}"
    returncode, stdout, stderr = run_adb_command(enable_command)

    if returncode == 0:
        if check_package_enabled(serial_number, package_name):
            return "success"
        else:
            return "success(default_state)"
    else:
        return "fail"


def save_results(results, serial_number):
    """결과를 파일에 저장합니다."""
    current_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"output_{current_time}.txt"

    try:
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("|No|SerialNumber|PackageName|cmd|Result|\n")
            f.write("-----\n")

            for i, result in enumerate(results, 1):
                f.write(f"|{i}|{result['serial']}|{result['package']}|{result['cmd']}|{result['result']}|\n")

        return filename
    except Exception as e:
        return None


class ADBPackageManagerGUI:
    def __init__(self):
        self.root = TkinterDnD.Tk()
        self.root.title("ADB Package Manager")
        self.root.geometry("800x700")

        self.results = []

        # 더블클릭 감지를 위한 변수
        self.last_click_time = 0
        self.click_threshold = 300  # 300ms 이내에 두 번 클릭하면 더블클릭으로 인식

        self.setup_ui()
        self.refresh_devices()

    def setup_ui(self):
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Device selection frame
        device_frame = ttk.LabelFrame(main_frame, text="Device Selection", padding="5")
        device_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))

        ttk.Label(device_frame, text="Connected Devices:").grid(row=0, column=0, sticky=tk.W)

        self.device_var = tk.StringVar()
        self.device_combo = ttk.Combobox(device_frame, textvariable=self.device_var, state="readonly", width=30)
        self.device_combo.grid(row=0, column=1, padx=(5, 5), sticky=(tk.W, tk.E))

        refresh_btn = ttk.Button(device_frame, text="Refresh", command=self.refresh_devices)
        refresh_btn.grid(row=0, column=2, padx=(5, 0))

        device_frame.columnconfigure(1, weight=1)

        # File selection frame
        file_frame = ttk.LabelFrame(main_frame, text="Package List Files", padding="5")
        file_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))

        # Uninstall file
        ttk.Label(file_frame, text="Uninstall List:").grid(row=0, column=0, sticky=tk.W)
        self.uninstall_var = tk.StringVar()
        self.uninstall_entry = ttk.Entry(file_frame, textvariable=self.uninstall_var, width=50)
        self.uninstall_entry.grid(row=0, column=1, padx=(5, 5), sticky=(tk.W, tk.E))
        ttk.Button(file_frame, text="Browse",
                   command=lambda: self.browse_file(self.uninstall_var)).grid(row=0, column=2)

        # Drag & Drop support for uninstall file
        self.uninstall_entry.drop_target_register(DND_FILES)
        self.uninstall_entry.dnd_bind('<<Drop>>', lambda e: self.handle_drop(e, self.uninstall_var))

        # Right double click event binding for uninstall entry
        self.uninstall_entry.bind('<Button-3>', lambda e: self.handle_right_click(e, self.uninstall_var))

        # Disable file
        ttk.Label(file_frame, text="Disable List:").grid(row=1, column=0, sticky=tk.W)
        self.disable_var = tk.StringVar()
        self.disable_entry = ttk.Entry(file_frame, textvariable=self.disable_var, width=50)
        self.disable_entry.grid(row=1, column=1, padx=(5, 5), sticky=(tk.W, tk.E))
        ttk.Button(file_frame, text="Browse",
                   command=lambda: self.browse_file(self.disable_var)).grid(row=1, column=2)

        # Drag & Drop support for disable file
        self.disable_entry.drop_target_register(DND_FILES)
        self.disable_entry.dnd_bind('<<Drop>>', lambda e: self.handle_drop(e, self.disable_var))

        # Right double click event binding for disable entry
        self.disable_entry.bind('<Button-3>', lambda e: self.handle_right_click(e, self.disable_var))

        # Enable file
        ttk.Label(file_frame, text="Enable List:").grid(row=2, column=0, sticky=tk.W)
        self.enable_var = tk.StringVar()
        self.enable_entry = ttk.Entry(file_frame, textvariable=self.enable_var, width=50)
        self.enable_entry.grid(row=2, column=1, padx=(5, 5), sticky=(tk.W, tk.E))
        ttk.Button(file_frame, text="Browse",
                   command=lambda: self.browse_file(self.enable_var)).grid(row=2, column=2)

        # Drag & Drop support for enable file
        self.enable_entry.drop_target_register(DND_FILES)
        self.enable_entry.dnd_bind('<<Drop>>', lambda e: self.handle_drop(e, self.enable_var))

        # Right double click event binding for enable entry
        self.enable_entry.bind('<Button-3>', lambda e: self.handle_right_click(e, self.enable_var))

        file_frame.columnconfigure(1, weight=1)

        # Control frame
        control_frame = ttk.Frame(main_frame)
        control_frame.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))

        self.execute_btn = ttk.Button(control_frame, text="Execute", command=self.execute_operations)
        self.execute_btn.pack(side=tk.LEFT, padx=(0, 5))

        self.save_btn = ttk.Button(control_frame, text="Save Results", command=self.save_results_to_file, state=tk.DISABLED)
        self.save_btn.pack(side=tk.LEFT)

        # Progress bar
        self.progress = ttk.Progressbar(main_frame, mode='indeterminate')
        self.progress.grid(row=3, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))

        # Results frame
        results_frame = ttk.LabelFrame(main_frame, text="Results", padding="5")
        results_frame.grid(row=4, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Results text area
        self.results_text = scrolledtext.ScrolledText(results_frame, height=20, width=80)
        self.results_text.pack(fill=tk.BOTH, expand=True)

        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(4, weight=1)

    def handle_right_click(self, event, var):
        """Handle right mouse button click and detect double click"""
        current_time = self.root.tk.call('clock', 'milliseconds')

        if hasattr(self, 'last_right_click_time') and hasattr(self, 'last_right_click_widget'):
            time_diff = current_time - self.last_right_click_time

            # 같은 위젯에서 더블클릭이 발생했는지 확인
            if (time_diff < self.click_threshold and
                    self.last_right_click_widget == event.widget and
                    var.get()):  # Entry가 비어있지 않은 경우만

                # Entry 내용 삭제
                var.set("")
                self.log_message(f"File entry cleared: {event.widget.winfo_name()}")

                # 다음 클릭이 트리플 클릭으로 인식되는 것을 방지
                self.last_right_click_time = 0
                return

        # 클릭 시간과 위젯 정보 저장
        self.last_right_click_time = current_time
        self.last_right_click_widget = event.widget

    def handle_drop(self, event, var):
        """Handle drag & drop files"""
        files = self.root.tk.splitlist(event.data)
        if files:
            var.set(files[0])

    def browse_file(self, var):
        """Browse for file"""
        filename = filedialog.askopenfilename(
            title="Select package list file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if filename:
            var.set(filename)

    def refresh_devices(self):
        """Refresh connected devices list"""
        devices = get_connected_devices()
        self.device_combo['values'] = devices
        if devices:
            self.device_combo.current(0)
        else:
            self.device_var.set("")

        # Update status
        if devices:
            self.log_message(f"Found {len(devices)} connected device(s): {', '.join(devices)}")
        else:
            self.log_message("No devices connected. Please connect a device and refresh.")

    def log_message(self, message):
        """Log message to results text area"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.results_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.results_text.see(tk.END)
        self.root.update_idletasks()

    def execute_operations(self):
        """Execute package operations in a separate thread"""
        if not self.device_var.get():
            messagebox.showerror("Error", "Please select a device.")
            return

        if not (self.uninstall_var.get() or self.disable_var.get() or self.enable_var.get()):
            messagebox.showerror("Error", "Please select at least one package list file.")
            return

        # Disable execute button and start progress
        self.execute_btn.config(state=tk.DISABLED)
        self.progress.start()

        # Clear previous results
        self.results = []
        self.results_text.delete(1.0, tk.END)

        # Start execution in separate thread
        thread = threading.Thread(target=self._execute_operations_thread)
        thread.daemon = True
        thread.start()

    def _execute_operations_thread(self):
        """Execute operations in separate thread"""
        try:
            serial_number = self.device_var.get()

            # Check device connection
            self.log_message("Checking device connection...")
            if not check_device_connected(serial_number):
                self.log_message(f"Error: Device '{serial_number}' not found or not connected.")
                return

            self.log_message("✓ Device is connected.")

            # Read package lists
            uninstall_packages = read_package_list(self.uninstall_var.get()) if self.uninstall_var.get() else []
            disable_packages = read_package_list(self.disable_var.get()) if self.disable_var.get() else []
            enable_packages = read_package_list(self.enable_var.get()) if self.enable_var.get() else []

            total_packages = len(uninstall_packages) + len(disable_packages) + len(enable_packages)

            if total_packages == 0:
                self.log_message("No packages to process.")
                return

            self.log_message(f"Processing {len(uninstall_packages)} uninstall, {len(disable_packages)} disable, {len(enable_packages)} enable operations...")

            # Process uninstall packages
            if uninstall_packages:
                self.log_message(f"\nStarting uninstall operations...")
                for i, package in enumerate(uninstall_packages, 1):
                    self.log_message(f"  [{i}/{len(uninstall_packages)}] Uninstalling: {package}")
                    result = uninstall_package(serial_number, package)
                    self.results.append({
                        'serial': serial_number,
                        'package': package,
                        'cmd': 'uninstall',
                        'result': result
                    })
                    self.log_message(f"    Result: {result}")

            # Process disable packages
            if disable_packages:
                self.log_message(f"\nStarting disable operations...")
                for i, package in enumerate(disable_packages, 1):
                    self.log_message(f"  [{i}/{len(disable_packages)}] Disabling: {package}")
                    result = disable_package(serial_number, package)
                    self.results.append({
                        'serial': serial_number,
                        'package': package,
                        'cmd': 'disable',
                        'result': result
                    })
                    self.log_message(f"    Result: {result}")

            # Process enable packages
            if enable_packages:
                self.log_message(f"\nStarting enable operations...")
                for i, package in enumerate(enable_packages, 1):
                    self.log_message(f"  [{i}/{len(enable_packages)}] Enabling: {package}")
                    result = enable_package(serial_number, package)
                    self.results.append({
                        'serial': serial_number,
                        'package': package,
                        'cmd': 'enable',
                        'result': result
                    })
                    self.log_message(f"    Result: {result}")

            # Show summary
            if self.results:
                self.show_summary()
                self.save_btn.config(state=tk.NORMAL)

        except Exception as e:
            self.log_message(f"Error: {str(e)}")
        finally:
            # Re-enable execute button and stop progress
            self.root.after(0, self._finish_execution)

    def _finish_execution(self):
        """Finish execution (called in main thread)"""
        self.progress.stop()
        self.execute_btn.config(state=tk.NORMAL)

    def show_summary(self):
        """Show execution summary"""
        success_count = sum(1 for r in self.results if r['result'].startswith('success'))
        already_count = sum(1 for r in self.results if r['result'].startswith('fail(already)'))
        not_installed_count = sum(1 for r in self.results if r['result'] == 'fail(not_installed)')
        fail_count = sum(1 for r in self.results if r['result'] == 'fail')
        total_count = len(self.results)

        self.log_message(f"\n{'=' * 50}")
        self.log_message("EXECUTION SUMMARY")
        self.log_message(f"{'=' * 50}")
        self.log_message(f"Total operations: {total_count}")
        self.log_message(f"  - Success: {success_count}")
        self.log_message(f"  - Already processed: {already_count}")
        self.log_message(f"  - Not installed: {not_installed_count}")
        self.log_message(f"  - Failed: {fail_count}")
        self.log_message(f"{'=' * 50}")

    def save_results_to_file(self):
        """Save results to file"""
        if not self.results:
            messagebox.showwarning("Warning", "No results to save.")
            return

        filename = save_results(self.results, self.device_var.get())
        if filename:
            self.log_message(f"Results saved to: {filename}")
            messagebox.showinfo("Success", f"Results saved to: {filename}")
        else:
            messagebox.showerror("Error", "Failed to save results.")

    def run(self):
        """Start the GUI application"""
        self.root.mainloop()


def main():
    try:
        app = ADBPackageManagerGUI()
        app.run()
    except ImportError:
        messagebox.showerror("Error", "tkinterdnd2 module is required. Please install it using:\npip install tkinterdnd2")
        sys.exit(1)
    except Exception as e:
        messagebox.showerror("Error", f"An unexpected error occurred: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()