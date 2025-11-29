import time
from datetime import datetime
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (UnexpectedAlertPresentException, TimeoutException,
                                        NoAlertPresentException, NoSuchElementException, StaleElementReferenceException)
from PIL import Image
import cv2
import numpy as np
import os
import warnings
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.action_chains import ActionChains
import base64
import json
import pandas as pd


# 终端颜色配置
class Color:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    RESET = '\033[0m'


warnings.filterwarnings('ignore')


class FastOCRRecognizer:
    def __init__(self, username, password, config, fill_form_time, click_offset=0):
        self.submit_success_time = None
        self.driver = None
        self.login_url = "http://travel.ceair.com/"
        self.home_url = "http://travel.ceair.com/home_f.do"
        self.team_booking_url = "http://travel.ceair.com/team/teamSearchFlightAction_initTeamSearch.do"

        self.username = username
        self.password = password
        self.config = config
        self.fill_form_time = fill_form_time
        self.click_offset = click_offset
        
        # 添加is_running检查函数，默认为始终运行
        self.is_running = lambda: True

        self.jfbym_api_config = {
            "token": "laelpIE8KHeuxsKx1Iyd4E9sC-IwWFbFviAIcp6r30U",
            "url": "https://api.jfbym.com/api/YmServer/customApi",
            "type_login": "10110",
            "type_fare": "10110"
        }

        self.xpath_config = {
            "team_name_input": "/html/body/div[3]/div[2]/div[2]/div/table/tbody[2]/tr[1]/td[3]",
            "contact_person_input": "/html/body/div[3]/div[2]/div[3]/div/div[2]/input",
            "contact_phone_input": "/html/body/div[3]/div[2]/div[3]/div/div[3]/input",
            "fare_page_captcha_img": "/html/body/div[3]/div[2]/div[5]/div/div/a",
            "fare_page_captcha_input": "/html/body/div[3]/div[2]/div[5]/div/div/input",
            "submit_button": "/html/body/div[3]/div[2]/div[6]/button"
        }

        self.second_segment_added = False
        self.max_retries = 300
        self.retry_interval = 0.3
        self.fare_page_max_wait_time = 60
        self.max_captcha_attempts = 20
        self.max_verification_attempts = 20

        self.captcha_params = {
            "max_switch_attempts": 10,
            "ai_timeout": 10
        }

    def init_driver(self):
        print(f"{Color.BLUE}[{self.username}] 🌐 启动无头Chrome浏览器...{Color.RESET}")

        options = webdriver.ChromeOptions()
        options.add_argument('--headless=new')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument('--window-size=1400,900')
        options.add_argument('--disable-extensions')
        options.add_argument('--disable-plugins')
        options.add_experimental_option('excludeSwitches', ['enable-logging'])

        try:
            driver_path = r"C:\Users\Lenovo\PycharmProjects\PythonProject\chromedriver.exe"
            if not os.path.exists(driver_path):
                print(f"{Color.RED}[{self.username}] ❌ chromedriver路径错误: {driver_path}{Color.RESET}")
                return False

            chrome_service = Service(executable_path=driver_path)
            self.driver = webdriver.Chrome(service=chrome_service, options=options)
            print(f"{Color.GREEN}[{self.username}] ✅ 无头浏览器启动成功{Color.RESET}")
            return True

        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 浏览器启动失败: {str(e)}{Color.RESET}")
            return False

    def encode_image_to_base64(self, image_path):
        try:
            with open(image_path, "rb") as image_file:
                return base64.b64encode(image_file.read()).decode('utf-8')
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 图像编码失败: {str(e)}{Color.RESET}")
            return None

    def call_jfbym_api(self, base64_image, captcha_type):
        try:
            request_data = {
                "token": self.jfbym_api_config["token"],
                "type": captcha_type,
                "image": base64_image
            }
            headers = {"Content-Type": "application/json"}

            print(f"{Color.BLUE}[{self.username}] 🤖 调用jfbym API（类型: {captcha_type}）...{Color.RESET}")
            start_time = time.time()
            response = requests.post(
                self.jfbym_api_config["url"],
                headers=headers,
                json=request_data,
                timeout=self.captcha_params["ai_timeout"]
            )
            end_time = time.time()
            print(f"{Color.BLUE}[{self.username}] ⚡ API耗时: {end_time - start_time:.2f}秒{Color.RESET}")

            response_json = response.json()
            print(f"{Color.BLUE}[{self.username}] 📥 API返回: {str(response_json)[:100]}...{Color.RESET}")

            if response.status_code == 200 and response_json.get("code") == 10000:
                data_detail = response_json.get("data", {})
                if data_detail.get("code") == 0:
                    captcha_result = data_detail.get("data", "").strip().upper()
                    print(f"{Color.GREEN}[{self.username}] 🎯 API识别结果: {captcha_result}{Color.RESET}")
                    return captcha_result

            print(f"{Color.RED}[{self.username}] ❌ API识别失败: 状态码{response.status_code}{Color.RESET}")
            return ""
        except requests.exceptions.Timeout:
            print(f"{Color.RED}[{self.username}] ❌ API请求超时{Color.RESET}")
            return ""
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ API调用异常: {str(e)}{Color.RESET}")
            return ""

    # ✅ 优化：增强弹窗处理 - 处理单个弹窗
    def handle_alert_fast(self):
        """处理单个弹窗，返回弹窗文本"""
        try:
            alert = self.driver.switch_to.alert
            alert_text = alert.text
            print(f"{Color.YELLOW}[{self.username}] ⚠️ 发现弹窗: {alert_text}{Color.RESET}")
            alert.accept()  # 点击确认
            time.sleep(0.1)  # 等待弹窗关闭
            return alert_text
        except NoAlertPresentException:
            return None
        except Exception as e:
            # 尝试强制处理
            try:
                self.driver.switch_to.alert.accept()
            except:
                pass
            return None

    # ✅ 优化：循环清理所有弹窗
    def check_and_handle_alerts(self, max_alerts=10):
        """循环处理所有弹窗，最多处理max_alerts个"""
        alert_count = 0
        last_alert_text = None

        while alert_count < max_alerts:
            try:
                alert = self.driver.switch_to.alert
                alert_text = alert.text
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 处理弹窗[{alert_count + 1}]: {alert_text}{Color.RESET}")
                alert.accept()
                alert_count += 1
                last_alert_text = alert_text
                time.sleep(0.1)  # 等待弹窗关闭
            except NoAlertPresentException:
                break
            except Exception:
                try:
                    self.driver.switch_to.alert.accept()
                    alert_count += 1
                    time.sleep(0.1)
                except:
                    break

        if alert_count > 0:
            print(f"{Color.GREEN}[{self.username}] ✅ 共处理{alert_count}个弹窗{Color.RESET}")
        return last_alert_text

    # ✅ 优化：安全执行操作（自动处理弹窗）
    def safe_execute(self, action_func, action_name="操作", max_retries=3):
        """安全执行操作，自动处理弹窗异常"""
        for attempt in range(max_retries):
            try:
                # 先清理可能存在的弹窗
                self.check_and_handle_alerts()
                # 执行操作
                return action_func()
            except UnexpectedAlertPresentException as e:
                alert_text = str(e)
                print(f"{Color.YELLOW}[{self.username}] ⚠️ {action_name}时遇到弹窗，正在处理...{Color.RESET}")
                self.check_and_handle_alerts()
                if attempt < max_retries - 1:
                    time.sleep(0.2)
                    continue
            except Exception as e:
                if "unexpected alert" in str(e).lower():
                    self.check_and_handle_alerts()
                    if attempt < max_retries - 1:
                        time.sleep(0.2)
                        continue
                raise e
        return None

    # ✅ 优化：截图前先处理弹窗
    def capture_captcha(self, captcha_element, is_second_part=False):
        try:
            print(
                f"{Color.BLUE}[{self.username}] 📸 截取{'第二部分' if is_second_part else '第一部分'}验证码...{Color.RESET}")

            # ✅ 先清理弹窗
            self.check_and_handle_alerts()

            def do_screenshot():
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", captcha_element)
                self.driver.execute_script(
                    "arguments[0].style.display='block';arguments[0].style.visibility='visible';", captcha_element)
                filename = f"captcha_second_{self.username}.png" if is_second_part else f"captcha_login_{self.username}.png"
                captcha_element.screenshot(filename)
                return filename

            # ✅ 使用安全执行
            filename = self.safe_execute(do_screenshot, "截图")
            if not filename:
                return None

            if not os.path.exists(filename) or os.path.getsize(filename) < 1000:
                print(
                    f"{Color.YELLOW}[{self.username}] ⚠️ 截图异常，文件大小: {os.path.getsize(filename) if os.path.exists(filename) else 0}字节{Color.RESET}")
                return None

            img = Image.open(filename)
            print(f"{Color.GREEN}[{self.username}] 📸 截图完成: {img.size[0]}x{img.size[1]}{Color.RESET}")
            return filename
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return None
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 截图失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()  # 确保清理弹窗
            return None

    def _switch_captcha_and_wait(self, captcha_element):
        try:
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            ActionChains(self.driver).move_to_element(captcha_element).click().perform()
            time.sleep(self.retry_interval)
            print(f"{Color.GREEN}[{self.username}] 🔄 验证码已切换{Color.RESET}")
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 切换验证码失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()

    def recognize_login_captcha(self, captcha_element):
        try:
            print(f"{Color.BLUE}[{self.username}] 🔍 开始第一部分（登录页）验证码识别...{Color.RESET}")
            attempted_codes = []
            error_history = []

            for attempt in range(self.captcha_params["max_switch_attempts"]):
                print(
                    f"{Color.BLUE}[{self.username}] 🔄 第一部分识别尝试 {attempt + 1}/{self.captcha_params['max_switch_attempts']}{Color.RESET}")

                # ✅ 每次尝试前都清理弹窗
                self.check_and_handle_alerts()

                if error_history:
                    for i, error in enumerate(error_history[-3:], 1):  # 只显示最近3条
                        print(f"{Color.YELLOW}[{self.username}] ⚠️ 前次错误{i}: {error}{Color.RESET}")

                captcha_path = self.capture_captcha(captcha_element, is_second_part=False)
                if not captcha_path:
                    error_msg = "截图失败"
                    error_history.append(error_msg)
                    self._switch_captcha_and_wait(captcha_element)
                    continue

                base64_image = self.encode_image_to_base64(captcha_path)
                if not base64_image:
                    error_msg = "base64编码失败"
                    error_history.append(error_msg)
                    self._switch_captcha_and_wait(captcha_element)
                    continue

                captcha_code = self.call_jfbym_api(base64_image, self.jfbym_api_config["type_login"])

                if captcha_code in attempted_codes:
                    error_msg = f"结果重复: {captcha_code}"
                    error_history.append(error_msg)
                    self._switch_captcha_and_wait(captcha_element)
                    continue

                if captcha_code and len(captcha_code) == 4 and captcha_code.isalnum():
                    attempted_codes.append(captcha_code)
                    print(f"{Color.GREEN}[{self.username}] ✅ 第一部分验证码结果: {captcha_code}{Color.RESET}")
                    return captcha_code
                else:
                    error_msg = f"无效结果（需4位字母/数字）: {captcha_code}"
                    error_history.append(error_msg)
                    attempted_codes.append(captcha_code if captcha_code else "空")
                    self._switch_captcha_and_wait(captcha_element)

            print(f"{Color.RED}[{self.username}] ❌ 第一部分识别达到最大尝试次数{Color.RESET}")
            return ""
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return ""
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 第一部分验证码识别异常: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return ""

    def recognize_fare_captcha(self, captcha_element):
        try:
            print(f"{Color.BLUE}[{self.username}] 🔍 开始第二部分（运价页）验证码识别...{Color.RESET}")
            attempted_codes = []
            error_history = []

            for attempt in range(self.captcha_params["max_switch_attempts"]):
                print(
                    f"{Color.BLUE}[{self.username}] 🔄 第二部分识别尝试 {attempt + 1}/{self.captcha_params['max_switch_attempts']}{Color.RESET}")

                # ✅ 每次尝试前都清理弹窗
                self.check_and_handle_alerts()

                if error_history:
                    for i, error in enumerate(error_history[-3:], 1):
                        print(f"{Color.YELLOW}[{self.username}] ⚠️ 前次错误{i}: {error}{Color.RESET}")

                captcha_path = self.capture_captcha(captcha_element, is_second_part=True)
                if not captcha_path:
                    error_msg = "截图失败"
                    error_history.append(error_msg)
                    self._switch_captcha_and_wait(captcha_element)
                    continue

                base64_image = self.encode_image_to_base64(captcha_path)
                if not base64_image:
                    error_msg = "base64编码失败"
                    error_history.append(error_msg)
                    self._switch_captcha_and_wait(captcha_element)
                    continue

                captcha_code = self.call_jfbym_api(base64_image, self.jfbym_api_config["type_fare"])

                if captcha_code in attempted_codes:
                    error_msg = f"结果重复: {captcha_code}"
                    error_history.append(error_msg)
                    self._switch_captcha_and_wait(captcha_element)
                    continue

                if captcha_code and len(captcha_code) >= 3:
                    if len(captcha_code) > 4:
                        captcha_code = captcha_code[:4]
                    attempted_codes.append(captcha_code)
                    print(f"{Color.GREEN}[{self.username}] ✅ 第二部分验证码结果: {captcha_code}{Color.RESET}")
                    return captcha_code
                else:
                    error_msg = f"无效结果: {captcha_code}"
                    error_history.append(error_msg)
                    attempted_codes.append(captcha_code if captcha_code else "空")
                    self._switch_captcha_and_wait(captcha_element)

            print(f"{Color.RED}[{self.username}] ❌ 第二部分识别达到最大尝试次数{Color.RESET}")
            return ""
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return ""
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 第二部分验证码识别异常: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return ""

    def cleanup_temp_files(self):
        temp_files = [
            f"captcha_login_{self.username}.png",
            f"captcha_second_{self.username}.png",
        ]
        cleaned = 0
        for file in temp_files:
            if os.path.exists(file):
                try:
                    os.remove(file)
                    cleaned += 1
                except:
                    pass
        if cleaned > 0:
            print(f"{Color.BLUE}[{self.username}] 🗑️ 清理了{cleaned}个临时文件{Color.RESET}")

    # ✅ 优化：检查登录状态时处理弹窗
    def check_login_success(self):
        try:
            print(f"{Color.BLUE}[{self.username}] 🔍 检查登录状态...{Color.RESET}")

            # ✅ 先处理所有弹窗
            self.check_and_handle_alerts()

            current_url = self.driver.current_url
            if current_url != self.login_url and "login" not in current_url.lower():
                print(f"{Color.GREEN}[{self.username}] ✅ URL变化，疑似登录成功{Color.RESET}")
                return True

            try:
                self.driver.find_element(By.ID, "img")
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 仍在登录页面（验证码存在）{Color.RESET}")
            except NoSuchElementException:
                print(f"{Color.GREEN}[{self.username}] ✅ 验证码消失，登录成功{Color.RESET}")
                return True
            except UnexpectedAlertPresentException:
                self.check_and_handle_alerts()
                return False

            login_success_indicators = [
                (By.ID, "normal_team"),
                (By.ID, "adtNum"),
                (By.XPATH, "//a[@class='menu_bs' and text()='预订中心']"),
                (By.XPATH, "//input[@name='team.adtNum']"),
            ]

            for locator_type, locator_value in login_success_indicators:
                try:
                    element = self.driver.find_element(locator_type, locator_value)
                    if element.is_displayed():
                        print(f"{Color.GREEN}[{self.username}] ✅ 找到登录后元素: {locator_value}{Color.RESET}")
                        return True
                except NoSuchElementException:
                    continue
                except UnexpectedAlertPresentException:
                    self.check_and_handle_alerts()
                    continue

            page_source = self.driver.page_source.lower()
            success_keywords = ["预订中心", "团队预订", "临时团", "normal_team"]
            for keyword in success_keywords:
                if keyword in page_source:
                    print(f"{Color.GREEN}[{self.username}] ✅ 页面含登录特征: {keyword}{Color.RESET}")
                    return True

            print(f"{Color.RED}[{self.username}] ❌ 未检测到登录成功标志{Color.RESET}")
            return False
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 检查登录状态失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def refresh_captcha_fast(self):
        try:
            print(f"{Color.BLUE}[{self.username}] 🔄 刷新第一部分（登录页）验证码...{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            captcha_img = self.driver.find_element(By.ID, "img")
            captcha_img.click()
            time.sleep(self.retry_interval)
            self.check_and_handle_alerts()  # ✅ 刷新后再清理
            return True
        except NoSuchElementException:
            print(f"{Color.YELLOW}[{self.username}] ⚠️ 验证码不存在，疑似已登录{Color.RESET}")
            return False
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 刷新验证码失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def navigate_to_team_booking(self):
        try:
            print(f"{Color.BLUE}[{self.username}] 🎯 导航到团队预订页面...{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            self.driver.get(self.team_booking_url)
            time.sleep(0.5)
            self.check_and_handle_alerts()  # ✅ 导航后清理弹窗

            wait = WebDriverWait(self.driver, 10, poll_frequency=0.5)
            wait.until(EC.element_to_be_clickable((By.ID, "normal_team")))
            print(f"{Color.GREEN}[{self.username}] ✅ 成功进入团队预订页面{Color.RESET}")
            return True
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 导航失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    # ✅ 优化：安全填写输入框
    def safe_fill_input(self, xpath, value, is_readonly=False, is_date=False):
        try:
            # ✅ 先清理弹窗
            self.check_and_handle_alerts()

            input_elem = self.driver.find_element(By.XPATH, xpath)
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", input_elem)

            if is_readonly:
                self.driver.execute_script("arguments[0].click();", input_elem)
                print(f"{Color.GREEN}[{self.username}] ✅ 点击只读字段: {xpath}{Color.RESET}")
                return True

            if is_date:
                self.driver.execute_script(f"arguments[0].value = '{value}';", input_elem)
                self.driver.execute_script("arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                                           input_elem)
                print(f"{Color.GREEN}[{self.username}] ✅ 设置日期: {value}{Color.RESET}")
                return True

            self.driver.execute_script(f"arguments[0].value = '{value}';", input_elem)
            self.driver.execute_script("arguments[0].dispatchEvent(new Event('input'));", input_elem)
            self.driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", input_elem)
            print(f"{Color.GREEN}[{self.username}] ✅ 填写内容: {value}{Color.RESET}")
            return True
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 填写失败({xpath}): {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def wait_for_element_immediate(self, xpath, timeout=2, poll_frequency=0.1):
        try:
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            wait = WebDriverWait(self.driver, timeout, poll_frequency=poll_frequency)
            element = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
            return element
        except TimeoutException:
            return None
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return None

    def wait_for_flight_table(self):
        try:
            print(f"{Color.BLUE}[{self.username}] ⏳ 等待航班表格加载...{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            wait = WebDriverWait(self.driver, 5)
            flight_table = wait.until(EC.visibility_of_element_located((By.XPATH, "//table[@class='table']")))
            print(f"{Color.GREEN}[{self.username}] ✅ 航班表格加载完成{Color.RESET}")
            return True
        except TimeoutException:
            print(f"{Color.RED}[{self.username}] ❌ 航班表格加载超时{Color.RESET}")
            return False
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False

    def check_flight_status(self, flight_row_xpath):
        try:
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            action_td_xpath = f"{flight_row_xpath}/td[last()]"
            action_td = self.driver.find_element(By.XPATH, action_td_xpath)

            try:
                action_td.find_element(By.XPATH, ".//input[@value='预定该航班>>']")
                print(f"{Color.GREEN}[{self.username}] ✅ 航班状态: 可预订{Color.RESET}")
                return "bookable"
            except NoSuchElementException:
                pass

            try:
                action_td.find_element(By.XPATH, ".//input[@value='散客置换>>']")
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 航班状态: 散客置换{Color.RESET}")
                return "replaceable"
            except NoSuchElementException:
                pass

            if "座位紧张" in action_td.text:
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 航班状态: 座位紧张{Color.RESET}")
                return "seat紧张"

            print(f"{Color.YELLOW}[{self.username}] ⚠️ 航班状态: 未知({action_td.text}){Color.RESET}")
            return "unknown"
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return "error"
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 检查航班状态失败: {str(e)}{Color.RESET}")
            return "error"

    def book_flight(self, flight_number, segment_name, is_first_segment=False):
        try:
            print(f"{Color.BLUE}[{self.username}] 🔍 查找{segment_name}航班: {flight_number}{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗

            if not self.wait_for_flight_table():
                return False

            flight_row_xpath = f"//td[text()='{flight_number}']/parent::tr"
            wait = WebDriverWait(self.driver, 5)

            try:
                flight_row = wait.until(EC.visibility_of_element_located((By.XPATH, flight_row_xpath)))
                print(f"{Color.GREEN}[{self.username}] ✅ 找到{segment_name}航班{Color.RESET}")
            except TimeoutException:
                print(f"{Color.RED}[{self.username}] ❌ 未找到{segment_name}航班{Color.RESET}")
                return False

            if is_first_segment:
                flight_status = self.check_flight_status(flight_row_xpath)
                if flight_status != "bookable":
                    print(f"{Color.RED}[{self.username}] ❌ {segment_name}航班状态不符合要求{Color.RESET}")
                    return False

            book_button_xpath = f"{flight_row_xpath}/td[last()]/input[@value='预定该航班>>']"
            try:
                book_button = wait.until(EC.element_to_be_clickable((By.XPATH, book_button_xpath)))
                self.driver.execute_script("arguments[0].click();", book_button)
                time.sleep(0.3)
                self.check_and_handle_alerts()  # ✅ 点击后清理弹窗
                print(f"{Color.GREEN}[{self.username}] ✅ {segment_name}航班预订成功{Color.RESET}")
                return True
            except TimeoutException:
                print(f"{Color.RED}[{self.username}] ❌ 未找到{segment_name}预订按钮{Color.RESET}")
                return False
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 预订{segment_name}航班失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def wait_for_fill_form_time(self):
        print(f"{Color.BLUE}[{self.username}] ⏰ 开始等待表单填写时间: {self.fill_form_time}{Color.RESET}")

        now = datetime.now()
        try:
            target_time_obj = datetime.strptime(self.fill_form_time, "%H:%M:%S").time()
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 解析填表时间失败: {self.fill_form_time}，错误: {str(e)}{Color.RESET}")
            return

        target_dt = now.replace(
            hour=target_time_obj.hour,
            minute=target_time_obj.minute,
            second=target_time_obj.second,
            microsecond=0
        )

        if target_dt <= now:
            print(
                f"{Color.YELLOW}[{self.username}] ⚠️ 当前时间已晚于目标时间 {self.fill_form_time}，直接开始填写表单{Color.RESET}")
            return

        last_log_second = -1
        while True:
            now = datetime.now()
            remain = (target_dt - now).total_seconds()

            if remain <= 0:
                print(f"{Color.GREEN}[{self.username}] ⏰ 表单填写时间到达: {now.strftime('%H:%M:%S')}{Color.RESET}")
                break

            if now.second != last_log_second:
                last_log_second = now.second
                print(
                    f"[{self.username}] 当前时间: {now.strftime('%H:%M:%S')} | "
                    f"等待填写时间: {self.fill_form_time} | 剩余 {remain:.2f} 秒",
                    end="\r"
                )

            if remain > 1:
                sleep_interval = min(0.2, remain / 2)
            else:
                sleep_interval = max(0.01, remain / 5)

            time.sleep(sleep_interval)

    def fill_team_booking_form_with_retry(self):
        for attempt in range(self.max_retries):
            # 检查是否已停止
            if not self.is_running():
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 任务已被停止，终止表单填写{Color.RESET}")
                return False
                
            try:
                print(f"{Color.BLUE}[{self.username}] 🔄 表单填写尝试 {attempt + 1}/{self.max_retries}{Color.RESET}")

                # ✅ 每次尝试前清理弹窗
                self.check_and_handle_alerts()

                if not self.navigate_to_team_booking():
                    time.sleep(self.retry_interval)
                    continue

                self.check_and_handle_alerts()
                wait = WebDriverWait(self.driver, 10)

                try:
                    normal_team_label = wait.until(
                        EC.element_to_be_clickable((By.XPATH, "//label[@for='normal_team']")))
                    normal_team_label.click()
                    print(f"{Color.GREEN}[{self.username}] ✅ 选择临时团{Color.RESET}")
                except TimeoutException:
                    print(f"{Color.RED}[{self.username}] ❌ 找不到临时团选项{Color.RESET}")
                    time.sleep(self.retry_interval)
                    continue

                self.wait_for_fill_form_time()
                self.check_and_handle_alerts()  # ✅ 等待后清理弹窗

                passenger_xpath = "/html/body/div[4]/div[2]/form/div/div[2]/input[2]"
                if not self.safe_fill_input(passenger_xpath, self.config['passenger_count']):
                    time.sleep(self.retry_interval)
                    continue

                self.check_and_handle_alerts()

                print(f"{Color.BLUE}[{self.username}] ✈️ 填写第一段行程...{Color.RESET}")
                dep1_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div/input[1]"
                if not self.safe_fill_input(dep1_xpath, self.config['dep_city_1']):
                    time.sleep(self.retry_interval)
                    continue

                arr1_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div/input[2]"
                if not self.safe_fill_input(arr1_xpath, self.config['arr_city_1']):
                    time.sleep(self.retry_interval)
                    continue

                date1_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div/input[3]"
                if not self.safe_fill_input(date1_xpath, self.config['dep_date_1'], is_date=True):
                    time.sleep(self.retry_interval)
                    continue

                print(
                    f"{Color.BLUE}[{self.username}] 📍 第一段: {self.config['dep_city_1']}→{self.config['arr_city_1']}({self.config['dep_date_1']}){Color.RESET}")
                self.check_and_handle_alerts()

                flight_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div/input[4]"
                if not self.safe_fill_input(flight_xpath, "", is_readonly=True):
                    time.sleep(self.retry_interval)
                    continue

                if self.book_flight(self.config['flight_no_1'], "第一段", is_first_segment=True):
                    return True
                else:
                    time.sleep(self.retry_interval)
                    continue
            except UnexpectedAlertPresentException:
                self.check_and_handle_alerts()
                time.sleep(self.retry_interval)
                continue
            except Exception as e:
                print(f"{Color.RED}[{self.username}] ❌ 表单填写失败: {str(e)}{Color.RESET}")
                self.check_and_handle_alerts()
                time.sleep(self.retry_interval)
                continue

        print(f"{Color.RED}[{self.username}] ❌ 表单填写达到最大重试次数{Color.RESET}")
        return False

    def add_return_segment(self):
        if self.second_segment_added:
            print(f"{Color.BLUE}[{self.username}] ℹ️ 返程段已添加，跳过{Color.RESET}")
            return True

        try:
            print(f"{Color.BLUE}[{self.username}] ➕ 开始添加返程段...{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗

            dep2_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div[2]/input[1]"
            arr2_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div[2]/input[2]"
            date2_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div[2]/input[3]"
            flight2_xpath = "/html/body/div[4]/div[2]/form/div/div[3]/div[2]/input[4]"

            dep2_xpath_backup = "/html/body/div[2]/div[2]/form/div/div[3]/div[2]/input[1]"
            arr2_xpath_backup = "/html/body/div[2]/div[2]/form/div/div[3]/div[2]/input[2]"
            date2_xpath_backup = "/html/body/div[2]/div[2]/form/div/div[3]/div[2]/input[3]"
            flight2_xpath_backup = "/html/body/div[2]/div[2]/form/div/div[3]/div[2]/input[4]"

            dep_element = self.wait_for_element_immediate(dep2_xpath, timeout=0.5)
            if dep_element:
                print(f"{Color.BLUE}[{self.username}] ℹ️ 返程段已存在{Color.RESET}")
                self.second_segment_added = True
            else:
                add_button = None
                try:
                    add_button = self.wait_for_element_immediate(
                        "//span[contains(@class, 'add hand lft') and text()='增加']", timeout=1)
                except:
                    try:
                        add_button = self.wait_for_element_immediate("/html/body/div[4]/div[2]/form/div/div[3]/div/a",
                                                                     timeout=1)
                    except:
                        print(f"{Color.RED}[{self.username}] ❌ 未找到增加按钮{Color.RESET}")
                        return False

                if add_button:
                    self.driver.execute_script("arguments[0].click();", add_button)
                    print(f"{Color.GREEN}[{self.username}] ✅ 点击增加按钮{Color.RESET}")
                    self.second_segment_added = True

                    start_time = time.time()
                    while time.time() - start_time < 3:
                        self.check_and_handle_alerts()  # ✅ 循环中清理弹窗
                        dep_element = self.wait_for_element_immediate(dep2_xpath, timeout=0.2)
                        if dep_element:
                            break
                        dep_element = self.wait_for_element_immediate(dep2_xpath_backup, timeout=0.2)
                        if dep_element:
                            dep2_xpath = dep2_xpath_backup
                            arr2_xpath = arr2_xpath_backup
                            date2_xpath = date2_xpath_backup
                            flight2_xpath = flight2_xpath_backup
                            break
                    else:
                        print(f"{Color.RED}[{self.username}] ❌ 等待返程输入框超时{Color.RESET}")
                        return False

            self.driver.execute_script("window.scrollTo(0, 400);")
            time.sleep(0.1)

            if not self.safe_fill_input(dep2_xpath, self.config['dep_city_2']):
                return False
            if not self.safe_fill_input(arr2_xpath, self.config['arr_city_2']):
                return False
            if not self.safe_fill_input(date2_xpath, self.config['dep_date_2'], is_date=True):
                return False

            print(
                f"{Color.BLUE}[{self.username}] 📍 返程段: {self.config['dep_city_2']}→{self.config['arr_city_2']}({self.config['dep_date_2']}){Color.RESET}")
            self.check_and_handle_alerts()

            if not self.safe_fill_input(flight2_xpath, "", is_readonly=True):
                return False

            if not self.book_flight(self.config['flight_no_2'], "返程"):
                return False

            time.sleep(0.3)
            self.check_and_handle_alerts()  # ✅ 操作后清理弹窗

            try:
                dep2_actual = self.driver.find_element(By.XPATH, dep2_xpath).get_attribute("value")
                arr2_actual = self.driver.find_element(By.XPATH, arr2_xpath).get_attribute("value")
                date2_actual = self.driver.find_element(By.XPATH, date2_xpath).get_attribute("value")
                if dep2_actual == self.config['dep_city_2'] and arr2_actual == self.config[
                    'arr_city_2'] and date2_actual == self.config['dep_date_2']:
                    print(f"{Color.GREEN}[{self.username}] ✅ 返程信息验证通过{Color.RESET}")
                else:
                    print(
                        f"{Color.YELLOW}[{self.username}] ⚠️ 返程信息不匹配: 预期{self.config['dep_city_2']}→{self.config['arr_city_2']}，实际{dep2_actual}→{arr2_actual}{Color.RESET}")
            except Exception as e:
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 验证返程信息失败: {str(e)}{Color.RESET}")

            return True
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 添加返程段失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            self.second_segment_added = False
            return False

    def search_fares(self):
        try:
            print(f"{Color.BLUE}[{self.username}] 💰 点击查找运价...{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗
            self.driver.execute_script("window.scrollTo(0, 600);")
            time.sleep(0.1)

            search_xpaths = [
                "/html/body/div[2]/div[2]/form/div/div[5]/input",
                "/html/body/div[4]/div[2]/form/div/div[5]/input"
            ]
            search_button = None

            for xpath in search_xpaths:
                try:
                    wait = WebDriverWait(self.driver, 8)
                    search_button = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
                    break
                except TimeoutException:
                    continue

            if not search_button:
                print(f"{Color.RED}[{self.username}] ❌ 未找到查找运价按钮{Color.RESET}")
                return False

            # ✅ 错峰点击
            if self.click_offset > 0:
                delay_seconds = self.click_offset / 1000.0
                print(f"{Color.BLUE}[{self.username}] ⏱️ 错峰延迟 {self.click_offset}ms 后点击查找运价...{Color.RESET}")
                time.sleep(delay_seconds)

            self.check_and_handle_alerts()  # ✅ 点击前再清理一次
            self.driver.execute_script("arguments[0].click();", search_button)
            time.sleep(0.3)
            self.check_and_handle_alerts()  # ✅ 点击后清理弹窗
            print(f"{Color.GREEN}[{self.username}] ✅ 查找运价请求已发送（偏移: {self.click_offset}ms）{Color.RESET}")
            return True
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 点击查找运价失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def wait_for_fare_page_elements(self):
        """智能等待运价页面加载"""
        try:
            print(f"{Color.BLUE}[{self.username}] ⏳ 等待运价页面元素加载（优化版）...{Color.RESET}")
            start_time = time.time()

            # 阶段1：等待页面响应
            print(f"{Color.BLUE}[{self.username}] 📍 阶段1: 等待页面响应...{Color.RESET}")
            phase1_timeout = 15

            page_ready_indicators = [
                "//div[contains(@class, 'fare')]",
                "//table[contains(@class, 'price')]",
                self.xpath_config["team_name_input"],
            ]

            phase1_success = False
            while time.time() - start_time < phase1_timeout:
                # ✅ 持续清理弹窗
                alert_text = self.check_and_handle_alerts()
                if alert_text and ("超时" in alert_text or "失败" in alert_text):
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 检测到错误弹窗: {alert_text}{Color.RESET}")
                    return False

                try:
                    loading_elements = self.driver.find_elements(By.XPATH,
                                                                 "//div[contains(@class, 'loading') or contains(@class, 'spinner')]")
                    if loading_elements and any(el.is_displayed() for el in loading_elements):
                        time.sleep(0.1)
                        continue
                except:
                    pass

                for indicator_xpath in page_ready_indicators:
                    try:
                        element = self.driver.find_element(By.XPATH, indicator_xpath)
                        if element.is_displayed():
                            print(f"{Color.GREEN}[{self.username}] ✅ 阶段1完成: 检测到页面响应{Color.RESET}")
                            phase1_success = True
                            break
                    except (NoSuchElementException, StaleElementReferenceException):
                        continue

                if phase1_success:
                    break
                time.sleep(0.1)

            if not phase1_success:
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 阶段1超时，继续尝试阶段2...{Color.RESET}")

            # 阶段2：等待具体表单元素可交互
            print(f"{Color.BLUE}[{self.username}] 📍 阶段2: 等待表单元素可交互...{Color.RESET}")
            elements_to_wait = [
                self.xpath_config["team_name_input"],
                self.xpath_config["contact_person_input"],
                self.xpath_config["contact_phone_input"],
                self.xpath_config["fare_page_captcha_img"],
                self.xpath_config["fare_page_captcha_input"],
                self.xpath_config["submit_button"]
            ]

            phase2_timeout = self.fare_page_max_wait_time - (time.time() - start_time)
            phase2_start = time.time()
            consecutive_success = 0
            required_consecutive = 3

            while time.time() - phase2_start < phase2_timeout:
                # ✅ 持续清理弹窗
                alert_text = self.check_and_handle_alerts()
                if alert_text and "超时" in alert_text:
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 检测到超时弹窗，需重新查询{Color.RESET}")
                    return False

                all_elements_ready = True
                for xpath in elements_to_wait:
                    try:
                        element = self.driver.find_element(By.XPATH, xpath)
                        if not element.is_displayed():
                            all_elements_ready = False
                            break
                        if element.tag_name.lower() == "input" and not element.is_enabled():
                            all_elements_ready = False
                            break
                    except (NoSuchElementException, StaleElementReferenceException):
                        all_elements_ready = False
                        break

                if all_elements_ready:
                    consecutive_success += 1
                    if consecutive_success >= required_consecutive:
                        elapsed = time.time() - start_time
                        print(
                            f"{Color.GREEN}[{self.username}] ✅ 运价页面元素全部加载完成（耗时: {elapsed:.2f}秒）{Color.RESET}")
                        return True
                else:
                    consecutive_success = 0

                time.sleep(0.15)

            print(
                f"{Color.RED}[{self.username}] ❌ 等待运价页面超时（已等待 {time.time() - start_time:.2f}秒）{Color.RESET}")
            return False

        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 等待运价页面失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def fill_fare_page_forms(self):
        try:
            print(f"{Color.BLUE}[{self.username}] 📝 填写运价页面表单...{Color.RESET}")
            self.check_and_handle_alerts()  # ✅ 先清理弹窗

            if not self.safe_fill_input(self.xpath_config["team_name_input"], self.config['team_name']):
                return False
            if not self.safe_fill_input(self.xpath_config["contact_person_input"], self.config['contact_person']):
                return False
            if not self.safe_fill_input(self.xpath_config["contact_phone_input"], self.config['contact_phone']):
                return False

            print(f"{Color.GREEN}[{self.username}] ✅ 运价页面表单填写完成{Color.RESET}")
            return True
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 填写运价表单失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def handle_fare_page_captcha_and_submit(self):
        try:
            print(f"{Color.BLUE}[{self.username}] 🔍 处理运价页面验证码...{Color.RESET}")
            captcha_attempt_history = []
            captcha_img = None

            for attempt in range(self.max_verification_attempts):
                print(
                    f"{Color.BLUE}[{self.username}] 🔄 验证码提交尝试 {attempt + 1}/{self.max_verification_attempts}{Color.RESET}")

                # ✅ 每次尝试前清理弹窗
                self.check_and_handle_alerts()

                if captcha_attempt_history:
                    for i, (code, result) in enumerate(captcha_attempt_history[-3:], 1):
                        print(f"{Color.YELLOW}[{self.username}] ⚠️ 历史{i}: {code} → {result}{Color.RESET}")

                if attempt == 0:
                    captcha_img_element = self.wait_for_element_immediate(self.xpath_config["fare_page_captcha_img"])
                    if not captcha_img_element:
                        print(f"{Color.RED}[{self.username}] ❌ 未找到验证码图片元素{Color.RESET}")
                        return False

                    try:
                        captcha_img = captcha_img_element.find_element(By.TAG_NAME, "img")
                    except NoSuchElementException:
                        print(f"{Color.RED}[{self.username}] ❌ 无法找到验证码图片{Color.RESET}")
                        return False
                else:
                    last_result = captcha_attempt_history[-1][1] if captcha_attempt_history else ""
                    if "验证码错误" in last_result:
                        print(f"{Color.YELLOW}[{self.username}] ⚠️ 上一次验证失败，刷新新验证码...{Color.RESET}")
                        self._switch_captcha_and_wait(captcha_img)
                        time.sleep(self.retry_interval)

                captcha_code = self.recognize_fare_captcha(captcha_img)
                if not captcha_code or len(captcha_code) < 3:
                    error_msg = "识别结果无效"
                    captcha_attempt_history.append((captcha_code or "空", error_msg))
                    continue

                if not self.safe_fill_input(self.xpath_config["fare_page_captcha_input"], captcha_code):
                    error_msg = "输入失败"
                    captcha_attempt_history.append((captcha_code, error_msg))
                    continue

                try:
                    self.check_and_handle_alerts()  # ✅ 提交前清理弹窗
                    submit_button = self.driver.find_element(By.XPATH, self.xpath_config["submit_button"])
                    self.driver.execute_script("arguments[0].click();", submit_button)
                    print(f"{Color.GREEN}[{self.username}] ✅ 提交验证码: {captcha_code}{Color.RESET}")
                except Exception as e:
                    error_msg = f"提交失败: {str(e)}"
                    captcha_attempt_history.append((captcha_code, error_msg))
                    self.check_and_handle_alerts()
                    return False

                time.sleep(self.retry_interval)
                alert_text = self.check_and_handle_alerts()

                if not alert_text:
                    self.submit_success_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    captcha_attempt_history.append((captcha_code, "提交成功"))
                    print(
                        f"{Color.GREEN}[{self.username}] 🎉 订单提交成功！时间: {self.submit_success_time}{Color.RESET}")
                    return True
                elif "验证码错误" in alert_text:
                    captcha_attempt_history.append((captcha_code, f"验证失败: {alert_text}"))
                    continue
                else:
                    captcha_attempt_history.append((captcha_code, f"未知错误: {alert_text}"))
                    return "timeout" if "超时" in alert_text else False

            print(f"{Color.RED}[{self.username}] ❌ 达到最大验证次数{Color.RESET}")
            return False
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 验证码处理异常: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def process_fare_page(self):
        try:
            print(f"{Color.BLUE}[{self.username}] {'=' * 50}{Color.RESET}")
            print(f"{Color.BLUE}[{self.username}] 📋 开始处理运价页面{Color.RESET}")
            print(f"{Color.BLUE}[{self.username}] {'=' * 50}{Color.RESET}")

            if not self.wait_for_fare_page_elements():
                print(f"{Color.YELLOW}[{self.username}] 🔄 需要重新执行预订流程{Color.RESET}")
                return "restart"

            if not self.fill_fare_page_forms():
                return False

            result = self.handle_fare_page_captcha_and_submit()
            if result == "restart" or result == "timeout":
                return "restart"

            return result
        except UnexpectedAlertPresentException:
            self.check_and_handle_alerts()
            return False
        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 处理运价页面失败: {str(e)}{Color.RESET}")
            self.check_and_handle_alerts()
            return False

    def execute_booking_process(self):
        self.submit_success_time = None
        max_booking_attempts = 3

        # 检查是否已停止
        if not self.is_running():
            print(f"{Color.YELLOW}[{self.username}] ⚠️ 任务已被停止，终止预订流程{Color.RESET}")
            return None
            
        for attempt in range(max_booking_attempts):
            # 检查是否已停止
            if not self.is_running():
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 任务已被停止，终止预订尝试{Color.RESET}")
                return None
                
            try:
                print(
                    f"\n{Color.BLUE}[{self.username}] 🔄 预订流程尝试 {attempt + 1}/{max_booking_attempts}{Color.RESET}")
                self.second_segment_added = False
                self.check_and_handle_alerts()  # ✅ 每次尝试前清理弹窗

                if not self.fill_team_booking_form_with_retry():
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 表单填写失败，准备重试...{Color.RESET}")
                    time.sleep(self.retry_interval * 2)
                    continue

                if not self.add_return_segment():
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 返程段添加失败，尝试再次添加...{Color.RESET}")
                    if not self.add_return_segment():
                        time.sleep(self.retry_interval * 2)
                        continue

                time.sleep(0.5)
                if not self.search_fares():
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 运价查询失败，准备重试...{Color.RESET}")
                    time.sleep(self.retry_interval * 2)
                    continue

                fare_page_result = self.process_fare_page()
                if fare_page_result == "restart":
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 运价页需要重启流程，准备重试...{Color.RESET}")
                    continue
                elif fare_page_result:
                    if isinstance(self.submit_success_time, str) and len(self.submit_success_time) > 10:
                        print(
                            f"{Color.GREEN}[{self.username}] ✅ 预订流程完成，提交时间: {self.submit_success_time}{Color.RESET}")
                        return self.submit_success_time
                    else:
                        print(
                            f"{Color.RED}[{self.username}] ❌ 提交时间格式异常: {self.submit_success_time}{Color.RESET}")
                        return None

            except UnexpectedAlertPresentException:
                self.check_and_handle_alerts()
                time.sleep(self.retry_interval * 2)
                continue
            except Exception as e:
                print(f"{Color.RED}[{self.username}] ❌ 预订流程第{attempt + 1}次尝试异常: {str(e)}{Color.RESET}")
                self.check_and_handle_alerts()
                time.sleep(self.retry_interval * 2)
                continue

        print(f"{Color.RED}[{self.username}] ❌ 达到最大预订尝试次数（{max_booking_attempts}次）{Color.RESET}")
        return None

    def main_login_process(self):
        print(f"\n{Color.BLUE}[{self.username}] ===== 启动登录流程 ====={Color.RESET}")
        login_success = False
        max_login_attempts = 12

        try:
            # 检查是否已停止
            if not self.is_running():
                print(f"{Color.YELLOW}[{self.username}] ⚠️ 任务已被停止，终止登录流程{Color.RESET}")
                return None
                
            if not self.init_driver():
                print(f"{Color.RED}[{self.username}] ❌ 浏览器初始化失败，终止流程{Color.RESET}")
                return None

            self.driver.get(self.login_url)
            print(f"{Color.BLUE}[{self.username}] 🌐 已打开登录页面{Color.RESET}")
            time.sleep(0.5)
            self.check_and_handle_alerts()  # ✅ 打开页面后清理弹窗

            wait = WebDriverWait(self.driver, 15)

            for attempt in range(max_login_attempts):
                # 检查是否已停止
                if not self.is_running():
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 任务已被停止，终止登录尝试{Color.RESET}")
                    return None
                    
                try:
                    print(f"\n{Color.BLUE}[{self.username}] 🔄 登录尝试 {attempt + 1}/{max_login_attempts}{Color.RESET}")

                    # ✅ 每次尝试前彻底清理所有弹窗
                    self.check_and_handle_alerts()
                    time.sleep(0.1)
                    self.check_and_handle_alerts()

                    if self.check_login_success():
                        login_success = True
                        break

                    # ✅ 输入用户名前清理弹窗
                    self.check_and_handle_alerts()
                    username_field = wait.until(EC.presence_of_element_located((By.ID, "j_username")))
                    self.driver.execute_script(f"arguments[0].value = '{self.username}';", username_field)
                    print(f"{Color.GREEN}[{self.username}] ✅ 已输入用户名{Color.RESET}")

                    # ✅ 输入密码前清理弹窗
                    self.check_and_handle_alerts()
                    password_field = self.driver.find_element(By.ID, "j_password")
                    self.driver.execute_script(f"arguments[0].value = '{self.password}';", password_field)
                    print(f"{Color.GREEN}[{self.username}] ✅ 已输入密码{Color.RESET}")

                    # ✅ 识别验证码前清理弹窗
                    self.check_and_handle_alerts()
                    captcha_img = wait.until(EC.presence_of_element_located((By.ID, "img")))
                    captcha_code = self.recognize_login_captcha(captcha_img)
                    if not captcha_code or len(captcha_code) != 4:
                        print(f"{Color.YELLOW}[{self.username}] ⚠️ 验证码无效，刷新重试{Color.RESET}")
                        self.refresh_captcha_fast()
                        continue

                    # ✅ 提交登录前清理弹窗
                    self.check_and_handle_alerts()
                    captcha_input = self.driver.find_element(By.ID, "kaptcha")
                    self.driver.execute_script(f"arguments[0].value = '{captcha_code}';", captcha_input)

                    self.check_and_handle_alerts()
                    login_button = self.driver.find_element(By.CLASS_NAME, "login_btn")
                    self.driver.execute_script("arguments[0].click();", login_button)
                    print(f"{Color.GREEN}[{self.username}] ✅ 已提交登录请求（验证码: {captcha_code}）{Color.RESET}")

                    # ✅ 提交后等待并清理弹窗
                    time.sleep(0.5)
                    self.check_and_handle_alerts()

                    if self.check_login_success():
                        login_success = True
                        break
                    else:
                        print(f"{Color.YELLOW}[{self.username}] ⚠️ 登录未成功，刷新验证码重试{Color.RESET}")
                        self.refresh_captcha_fast()

                except UnexpectedAlertPresentException as e:
                    print(f"{Color.YELLOW}[{self.username}] ⚠️ 登录尝试遇到弹窗，正在处理...{Color.RESET}")
                    self.check_and_handle_alerts()
                    if attempt < max_login_attempts - 1:
                        self.refresh_captcha_fast()
                    continue
                except Exception as e:
                    print(f"{Color.RED}[{self.username}] ❌ 登录尝试异常: {str(e)}{Color.RESET}")
                    self.check_and_handle_alerts()
                    if attempt < max_login_attempts - 1:
                        self.refresh_captcha_fast()
                    continue

            self.cleanup_temp_files()

            if login_success:
                print(f"{Color.GREEN}[{self.username}] 🎉 登录成功！开始预订流程...{Color.RESET}")
                submit_time = self.execute_booking_process()
                return submit_time
            else:
                print(f"{Color.RED}[{self.username}] ❌ 所有登录尝试失败（{max_login_attempts}次）{Color.RESET}")
                return None

        except Exception as e:
            print(f"{Color.RED}[{self.username}] ❌ 登录主流程异常: {str(e)}{Color.RESET}")
            self.cleanup_temp_files()
            return None
        finally:
            if self.driver:
                self.driver.quit()
                print(f"{Color.BLUE}[{self.username}] 🔚 浏览器已关闭{Color.RESET}")


def read_configs_from_json():
    config_path = r"D:\东航项目\configs.json"
    required_fields = [
        "configId", "passenger_count", "dep_city_1", "arr_city_1",
        "dep_date_1", "flight_no_1", "dep_city_2", "arr_city_2",
        "dep_date_2", "flight_no_2", "team_name", "contact_person", "contact_phone"
    ]

    try:
        if not os.path.exists(config_path):
            print(f"{Color.RED}❌ 配置文件不存在，请检查路径: {config_path}{Color.RESET}")
            return []

        with open(config_path, 'r', encoding='utf-8') as f:
            configs = json.load(f)

        if not isinstance(configs, list):
            print(f"{Color.RED}❌ 配置文件格式错误，应为列表类型{Color.RESET}")
            return []

        valid_configs = []
        for idx, config in enumerate(configs, 1):
            missing_fields = [field for field in required_fields if field not in config]
            if missing_fields:
                print(f"{Color.RED}❌ 配置项{idx}缺失字段: {', '.join(missing_fields)}{Color.RESET}")
                continue
            if any(c["configId"] == config["configId"] for c in valid_configs):
                print(f"{Color.RED}❌ 配置项{idx}的configId重复: {config['configId']}{Color.RESET}")
                continue
            valid_configs.append(config)

        print(f"{Color.GREEN}✅ 成功读取{len(valid_configs)}/{len(configs)}个有效配置{Color.RESET}")
        return valid_configs

    except json.JSONDecodeError:
        print(f"{Color.RED}❌ 配置文件格式错误（非JSON格式）{Color.RESET}")
        return []
    except Exception as e:
        print(f"{Color.RED}❌ 读取配置文件失败: {str(e)}{Color.RESET}")
        return []


def read_accounts_from_excel():
    excel_path = r"D:\东航项目\账号信息.xlsx"
    try:
        if not os.path.exists(excel_path):
            print(f"{Color.RED}❌ 账号文件不存在，请检查路径: {excel_path}{Color.RESET}")
            return []

        df = pd.read_excel(excel_path)

        required_columns = ["configId", "账号", "密码"]
        missing_cols = [col for col in required_columns if col not in df.columns]
        if missing_cols:
            print(f"{Color.RED}❌ 账号文件缺失列: {', '.join(missing_cols)}{Color.RESET}")
            return []

        accounts = []
        seen_config_ids = set()
        for _, row in df.iterrows():
            config_id = str(row["configId"]).strip()
            username = str(row["账号"]).strip()
            password = str(row["密码"]).strip()

            if not config_id or not username or not password:
                print(f"{Color.RED}❌ 账号信息不完整（configId={config_id}, 账号={username}）{Color.RESET}")
                continue

            if config_id in seen_config_ids:
                print(f"{Color.RED}❌ 账号configId重复: {config_id}{Color.RESET}")
                continue

            seen_config_ids.add(config_id)
            accounts.append({
                "configId": config_id,
                "username": username,
                "password": password
            })

        print(f"{Color.GREEN}✅ 成功读取{len(accounts)}/{len(df)}个有效账号{Color.RESET}")
        return accounts

    except Exception as e:
        print(f"{Color.RED}❌ 读取账号文件失败: {str(e)}{Color.RESET}")
        return []


def match_accounts_with_configs(accounts, configs):
    config_map = {config["configId"]: config for config in configs}
    matched = []

    for account in accounts:
        config_id = account["configId"]
        if config_id in config_map:
            matched.append({
                "username": account["username"],
                "password": account["password"],
                "config": config_map[config_id]
            })
            del config_map[config_id]
        else:
            print(f"{Color.YELLOW}⚠️ 账号{account['username']}的configId={config_id}无对应配置，已跳过{Color.RESET}")

    for config_id in config_map:
        print(f"{Color.YELLOW}⚠️ 配置{config_id}无对应账号，已跳过{Color.RESET}")

    print(f"{Color.GREEN}✅ 成功匹配{len(matched)}组账号与配置{Color.RESET}")
    return matched


def run_single_account(task, fill_form_time, click_offset=0):
    username = task["username"]
    password = task["password"]
    config = task["config"]
    result = {
        "username": username,
        "success": False,
        "config": config,
        "submit_time": None,
        "message": "初始化失败"
    }

    try:
        print(f"\n{Color.BLUE}=" * 80)
        print(f"{Color.BLUE}[{username}] 🌟 启动账号任务（configId: {config['configId']}，错峰偏移: {click_offset}ms）")
        print(f"{Color.BLUE}=" * 80 + f"{Color.RESET}")

        recognizer = FastOCRRecognizer(username, password, config, fill_form_time, click_offset)
        submit_time = recognizer.main_login_process()

        if isinstance(submit_time, str) and len(submit_time) >= 10:
            result["success"] = True
            result["submit_time"] = submit_time
            result["message"] = f"订单提交成功（时间: {submit_time}）"
            print(f"{Color.GREEN}[{username}] 🎉 任务执行成功{Color.RESET}")
        else:
            result["message"] = "执行失败（未获取到有效提交时间）"
            print(f"{Color.RED}[{username}] ❌ 任务执行失败{Color.RESET}")

        return result

    except Exception as e:
        error_msg = f"任务异常: {str(e)}"
        result["message"] = error_msg
        print(f"{Color.RED}[{username}] ❌ {error_msg}{Color.RESET}")
        return result


if __name__ == "__main__":
    import threading
    from datetime import datetime

    try:
        TARGET_TIME = "00:22:00"
        FILL_FORM_TIME = "00:00:15"
        CLICK_OFFSET_INTERVAL = 100
        OUTPUT_FILE = r"D:\东航项目\信息.txt"

        print(f"{Color.BLUE}=" * 80)
        print(f"{Color.BLUE}🚀 东航多账号自动化系统 v2.2（增强弹窗处理版）")
        print(f"{Color.BLUE}⏰ 整体任务启动时间: {TARGET_TIME}")
        print(f"{Color.BLUE}⏰ 表单填写目标时间: {FILL_FORM_TIME}")
        print(f"{Color.BLUE}⏱️ 错峰点击间隔: {CLICK_OFFSET_INTERVAL}ms")
        print(f"{Color.BLUE}📂 结果保存路径: {OUTPUT_FILE}")
        print(f"{Color.BLUE}=" * 80 + f"{Color.RESET}")

        while True:
            current_time = datetime.now().strftime("%H:%M:%S")
            if current_time >= TARGET_TIME:
                print(f"\n{Color.GREEN}⌚ 整体任务时间到达 {current_time}，开始初始化任务！{Color.RESET}")
                break
            print(f"当前时间: {current_time} | 任务启动时间: {TARGET_TIME}", end="\r")
            time.sleep(0.1)

        print(f"\n{Color.BLUE}📂 读取配置与账号信息...{Color.RESET}")
        configs = read_configs_from_json()
        accounts = read_accounts_from_excel()
        matched_tasks = match_accounts_with_configs(accounts, configs)

        if not matched_tasks:
            print(f"{Color.RED}❌ 无有效匹配的账号与配置，程序退出{Color.RESET}")
            exit(1)

        print(f"\n{Color.BLUE}📋 待执行任务列表（共{len(matched_tasks)}个）:{Color.RESET}")
        for i, task in enumerate(matched_tasks, 1):
            config = task["config"]
            offset = i * CLICK_OFFSET_INTERVAL
            print(
                f"{i}. 账号: {task['username']} | 去程: {config['dep_city_1']}→{config['arr_city_1']}({config['dep_date_1']}) | 错峰偏移: {offset}ms")

        print(f"\n{Color.BLUE}🚀 启动多线程执行任务...{Color.RESET}")
        threads = []
        results = []
        results_lock = threading.Lock()


        def thread_callback(task_result):
            with results_lock:
                results.append(task_result)


        for idx, task in enumerate(matched_tasks):
            click_offset = (idx + 1) * CLICK_OFFSET_INTERVAL
            thread = threading.Thread(
                target=lambda t, f, o: thread_callback(run_single_account(t, f, o)),
                args=(task, FILL_FORM_TIME, click_offset)
            )
            threads.append(thread)
            thread.start()

        print(f"\n{Color.BLUE}⏳ 等待所有任务完成（共{len(threads)}个线程）...{Color.RESET}")
        for thread in threads:
            thread.join()

        print(f"\n{Color.BLUE}💾 保存结果到文件...{Color.RESET}")
        os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
        success_tasks = [res for res in results if res["success"]]

        with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
            f.write(f"===== 执行汇总（{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}）=====\n")
            f.write(f"整体任务启动时间: {TARGET_TIME}\n")
            f.write(f"表单填写目标时间: {FILL_FORM_TIME}\n")
            f.write(f"错峰点击间隔: {CLICK_OFFSET_INTERVAL}ms\n")
            f.write(
                f"总任务数: {len(results)} | 成功: {len(success_tasks)} | 失败: {len(results) - len(success_tasks)}\n\n")

            if success_tasks:
                f.write("成功任务详情：\n")
                for i, res in enumerate(success_tasks, 1):
                    config = res["config"]
                    f.write(f"任务{i}：\n")
                    f.write(f"账号：{res['username']}\n")
                    f.write(f"去程航线：{config['dep_city_1']}→{config['arr_city_1']}\n")
                    f.write(f"去程日期：{config['dep_date_1']}\n")
                    f.write(f"返程航线：{config['dep_city_2']}→{config['arr_city_2']}\n")
                    f.write(f"返程日期：{config['dep_date_2']}\n")
                    f.write(f"提交时间：{res['submit_time']}\n")
                    f.write("-" * 50 + "\n")
            else:
                f.write("无成功任务\n")

        print(f"\n{Color.BLUE}=" * 80)
        print(f"{Color.BLUE}📊 任务执行汇总")
        print(f"{Color.BLUE}=" * 80 + f"{Color.RESET}")
        print(f"整体任务启动时间: {TARGET_TIME}")
        print(f"表单填写目标时间: {FILL_FORM_TIME}")
        print(f"错峰点击间隔: {CLICK_OFFSET_INTERVAL}ms")
        for res in results:
            status = f"{Color.GREEN}成功{Color.RESET}" if res["success"] else f"{Color.RED}失败{Color.RESET}"
            print(f"账号: {res['username']} | 状态: {status} | 详情: {res['message']}")

        print(f"\n{Color.GREEN}✅ 所有任务处理完毕，结果已保存至 {OUTPUT_FILE}{Color.RESET}")

    except KeyboardInterrupt:
        print(f"\n{Color.YELLOW}⏹️ 用户手动终止程序{Color.RESET}")
    except Exception as e:
        print(f"\n{Color.RED}❌ 主程序异常: {str(e)}{Color.RESET}")
    finally:
        print("\n程序结束")
