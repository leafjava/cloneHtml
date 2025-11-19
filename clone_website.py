from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
import time
import os
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import re
import json
import base64
import hashlib
import html as html_module

class WebsiteCloner:
    def __init__(self, url, output_dir="cloned_site", chromedriver_path=None):
        self.url = url
        self.output_dir = output_dir
        self.chromedriver_path = chromedriver_path
        self.driver = None
        self.downloaded_urls = set()
        self.domain = urlparse(url).netloc
        
        # 创建输出目录
        os.makedirs(output_dir, exist_ok=True)
        os.makedirs(os.path.join(output_dir, "css"), exist_ok=True)
        os.makedirs(os.path.join(output_dir, "js"), exist_ok=True)
        os.makedirs(os.path.join(output_dir, "images"), exist_ok=True)
        os.makedirs(os.path.join(output_dir, "fonts"), exist_ok=True)
        os.makedirs(os.path.join(output_dir, "assets"), exist_ok=True)
        os.makedirs(os.path.join(output_dir, "icons"), exist_ok=True)
        
        # 存储所有捕获的资源URL
        self.all_resource_urls = set()
    
    def setup_driver(self):
        """配置并启动Chrome浏览器"""
        chrome_options = Options()
        # 如果不想看到浏览器窗口，取消下面的注释启用无头模式
        # chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--window-size=1920,1080')
        chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        # 启用性能日志以捕获所有网络请求
        chrome_options.set_capability('goog:loggingPrefs', {'performance': 'ALL'})
        
        try:
            # 如果指定了chromedriver路径，使用指定路径
            if self.chromedriver_path:
                if os.path.exists(self.chromedriver_path):
                    print(f"使用指定的ChromeDriver: {self.chromedriver_path}")
                    service = Service(executable_path=self.chromedriver_path)
                    self.driver = webdriver.Chrome(service=service, options=chrome_options)
                else:
                    raise FileNotFoundError(f"ChromeDriver路径不存在: {self.chromedriver_path}")
            else:
                # 尝试自动查找常见路径
                possible_paths = [
                    "chromedriver.exe",  # 当前目录
                    "./chromedriver.exe",  # 当前目录
                    "chromedriver",  # Linux/Mac
                    "./chromedriver",  # Linux/Mac
                ]
                
                chromedriver_found = False
                for path in possible_paths:
                    if os.path.exists(path):
                        print(f"找到ChromeDriver: {path}")
                        service = Service(executable_path=path)
                        self.driver = webdriver.Chrome(service=service, options=chrome_options)
                        chromedriver_found = True
                        break
                
                # 如果都没找到，尝试使用系统PATH中的chromedriver
                if not chromedriver_found:
                    print("尝试使用系统PATH中的ChromeDriver...")
                    self.driver = webdriver.Chrome(options=chrome_options)
            
            print(f"✓ 浏览器驱动已启动")
        except Exception as e:
            print(f"✗ 启动浏览器驱动失败: {str(e)}")
            print("\n提示：")
            print("1. 请确保已安装Chrome浏览器")
            print("2. 请下载并配置ChromeDriver（版本需与Chrome浏览器匹配）")
            print("3. 将chromedriver.exe放在脚本同目录下，或在脚本中指定路径")
            print("4. ChromeDriver下载地址: https://chromedriver.chromium.org/")
            raise
    
    def wait_for_all_resources(self, max_wait_time=30):
        """等待所有资源加载完成"""
        print("等待所有资源加载...")
        start_time = time.time()
        
        while time.time() - start_time < max_wait_time:
            # 检查页面状态
            ready_state = self.driver.execute_script("return document.readyState")
            if ready_state != "complete":
                time.sleep(0.5)
                continue
            
            # 检查是否有正在进行的网络请求
            try:
                pending_requests = self.driver.execute_script("""
                    if (window.performance && window.performance.getEntriesByType) {
                        var resources = window.performance.getEntriesByType('resource');
                        // 检查是否有未完成的请求（duration为0表示可能还在加载）
                        var pending = resources.filter(r => {
                            // 忽略已完成或失败的请求
                            return r.transferSize === 0 && r.duration > 0.1;
                        });
                        return pending.length;
                    }
                    return 0;
                """)
                if pending_requests > 0:
                    time.sleep(0.5)
                    continue
            except:
                pass
            
            # 检查所有图片是否加载完成
            try:
                images_loaded = self.driver.execute_script("""
                    var images = document.querySelectorAll('img');
                    for (var i = 0; i < images.length; i++) {
                        if (!images[i].complete || images[i].naturalWidth === 0) {
                            return false;
                        }
                    }
                    return true;
                """)
                if not images_loaded:
                    time.sleep(0.5)
                    continue
            except:
                pass
            
            # 等待一小段时间确保没有新的请求
            time.sleep(3)
            break
        
        print(f"资源加载等待完成（耗时 {time.time() - start_time:.1f} 秒）")
    
    def scroll_page_to_trigger_lazy_load(self):
        """滚动页面以触发懒加载的内容（缓慢滚动，等待每段内容加载）"""
        print("缓慢滚动页面以触发懒加载...")
        
        # 获取初始页面高度
        total_height = self.driver.execute_script("return document.body.scrollHeight")
        viewport_height = self.driver.execute_script("return window.innerHeight")
        
        # 使用更小的滚动步长，更慢地滚动
        current_position = 0
        scroll_step = viewport_height // 4  # 每次滚动1/4视口高度
        
        scroll_count = 0
        max_scrolls = 50  # 防止无限循环
        
        while current_position < total_height and scroll_count < max_scrolls:
            scroll_count += 1
            
            # 滚动到当前位置
            self.driver.execute_script(f"window.scrollTo({{ top: {current_position}, behavior: 'smooth' }});")
            time.sleep(1.5)  # 等待内容加载（增加等待时间）
            
            # 等待该区域的图片加载
            self.driver.execute_script("""
                var images = document.querySelectorAll('img');
                images.forEach(function(img) {
                    if (img.src && !img.complete) {
                        var rect = img.getBoundingClientRect();
                        var viewHeight = window.innerHeight || document.documentElement.clientHeight;
                        // 如果图片在视口内或接近视口，触发加载
                        if (rect.top < viewHeight + 200 && rect.bottom > -200) {
                            var newSrc = img.src;
                            img.src = '';
                            img.src = newSrc;
                        }
                    }
                });
            """)
            time.sleep(1)  # 等待图片开始加载
            
            # 更新总高度（动态内容可能会增加页面高度）
            new_height = self.driver.execute_script("return document.body.scrollHeight")
            if new_height > total_height:
                total_height = new_height
            
            current_position += scroll_step
        
        # 滚动到底部
        self.driver.execute_script("window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });")
        time.sleep(2)  # 等待底部内容加载
        
        # 滚动回顶部（平滑滚动）
        self.driver.execute_script("window.scrollTo({ top: 0, behavior: 'smooth' });")
        time.sleep(2)  # 等待滚动完成
        
        print("页面滚动完成")
    
    def capture_all_resource_urls(self):
        """捕获页面中的所有资源URL（通过Performance API）"""
        print("捕获所有资源URL...")
        
        try:
            # 使用Performance API获取所有资源
            resources = self.driver.execute_script("""
                if (window.performance && window.performance.getEntriesByType) {
                    var resources = window.performance.getEntriesByType('resource');
                    return resources.map(r => r.name);
                }
                return [];
            """)
            
            for url in resources:
                if url and isinstance(url, str):
                    # 过滤掉data URL和blob URL
                    if not url.startswith('data:') and not url.startswith('blob:'):
                        self.all_resource_urls.add(url)
            
            print(f"捕获到 {len(self.all_resource_urls)} 个资源URL")
        except Exception as e:
            print(f"捕获资源URL时出错: {str(e)}")
    
    def wait_for_framer_init(self, max_wait_time=20):
        """等待Framer框架初始化完成"""
        print("等待Framer框架初始化...")
        start_time = time.time()
        
        while time.time() - start_time < max_wait_time:
            try:
                # 检查Framer相关对象是否已加载
                framer_ready = self.driver.execute_script("""
                    // 检查是否有Framer相关的脚本标签
                    var scripts = document.querySelectorAll('script[type="module"]');
                    var framerScripts = Array.from(scripts).filter(s => 
                        s.src && s.src.includes('framerusercontent.com')
                    );
                    
                    // 检查模块是否已加载（通过检查是否有framer相关的全局变量或DOM元素）
                    var hasFramerElements = document.querySelector('[data-framer-root]') !== null;
                    
                    // 检查是否有未完成的模块加载
                    var loadingModules = Array.from(scripts).filter(s => {
                        if (!s.src) return false;
                        // 如果脚本标签存在但模块可能还在加载
                        return s.hasAttribute('async') || s.hasAttribute('defer');
                    });
                    
                    return {
                        hasScripts: framerScripts.length > 0,
                        hasElements: hasFramerElements,
                        moduleScripts: scripts.length
                    };
                """)
                
                # 如果Framer元素已渲染，认为初始化完成
                if framer_ready and ('hasElements' in framer_ready) and framer_ready['hasElements']:
                    print("Framer框架已初始化")
                    time.sleep(2)  # 额外等待确保动画脚本已执行
                    return True
                
                time.sleep(0.5)
            except Exception as e:
                print(f"检查Framer状态时出错: {str(e)}")
                time.sleep(0.5)
        
        print("等待Framer初始化超时，继续执行...")
        return False
    
    def force_load_all_images(self):
        """强制加载所有图片（包括背景图片）"""
        print("强制加载所有图片...")
        self.driver.execute_script("""
            // 1. 加载所有img标签的图片
            var images = document.querySelectorAll('img');
            images.forEach(function(img) {
                if (img.src) {
                    // 如果是懒加载，移除lazy属性
                    if (img.loading === 'lazy') {
                        img.loading = 'eager';
                    }
                    // 如果未加载，强制加载
                    if (!img.complete || img.naturalWidth === 0) {
                        var newImg = new Image();
                        newImg.src = img.src;
                        // 也直接设置src来触发加载
                        var currentSrc = img.src;
                        img.src = '';
                        img.src = currentSrc;
                    }
                }
            });
            
            // 2. 加载所有带有背景图片的元素
            var allElements = document.querySelectorAll('*');
            allElements.forEach(function(el) {
                var style = window.getComputedStyle(el);
                var bgImage = style.backgroundImage;
                if (bgImage && bgImage !== 'none' && !bgImage.startsWith('data:')) {
                    // 提取URL
                    var match = bgImage.match(/url\\(["']?([^"')]+)["']?\\)/);
                    if (match && match[1]) {
                        var url = match[1];
                        // 预加载背景图片
                        var img = new Image();
                        img.src = url;
                    }
                }
            });
            
            // 3. 触发所有可能的图片加载事件
            var lazyImages = document.querySelectorAll('img[loading="lazy"], img[data-src], img[data-lazy]');
            lazyImages.forEach(function(img) {
                // 移除lazy属性
                img.removeAttribute('loading');
                img.removeAttribute('data-lazy');
                
                // 如果有data-src，移到src
                if (img.dataset.src) {
                    img.src = img.dataset.src;
                }
                
                // 触发load事件
                if (img.complete) {
                    img.dispatchEvent(new Event('load'));
                }
            });
        """)
        time.sleep(2)
    
    def trigger_scroll_animations(self):
        """触发滚动动画（模拟真实滚动事件）"""
        print("触发滚动动画...")
        
        # 先滚动到顶部
        self.driver.execute_script("window.scrollTo({ top: 0, behavior: 'instant' });")
        time.sleep(0.5)
        
        # 获取页面尺寸
        scroll_height = self.driver.execute_script("return Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
        viewport_height = self.driver.execute_script("return window.innerHeight")
        
        # 逐步滚动并触发事件
        scroll_steps = max(10, int(scroll_height / (viewport_height // 3)))
        step_size = scroll_height / scroll_steps if scroll_steps > 0 else viewport_height
        
        for i in range(scroll_steps + 1):
            position = int(i * step_size)
            self.driver.execute_script(f"""
                // 平滑滚动
                window.scrollTo({{
                    top: {position},
                    behavior: 'auto'
                }});
                
                // 触发所有相关事件
                window.dispatchEvent(new Event('scroll', {{ bubbles: true }}));
                document.dispatchEvent(new Event('scroll', {{ bubbles: true }}));
                
                // 触发resize事件（某些组件可能需要）
                window.dispatchEvent(new Event('resize', {{ bubbles: true }}));
                
                // 触发IntersectionObserver相关事件
                var observerElements = document.querySelectorAll('[data-framer-appear-id], [data-observer]');
                observerElements.forEach(function(el) {{
                    var rect = el.getBoundingClientRect();
                    var isVisible = rect.top < window.innerHeight + 100 && rect.bottom > -100;
                    if (isVisible) {{
                        // 触发自定义事件
                        el.dispatchEvent(new Event('intersect', {{ bubbles: true }}));
                        el.dispatchEvent(new Event('view', {{ bubbles: true }}));
                        // 触发animationstart（如果元素有动画）
                        if (el.style.animation) {{
                            el.dispatchEvent(new Event('animationstart', {{ bubbles: true }}));
                        }}
                    }}
                }});
                
                // 触发Framer相关的动画初始化
                if (window.requestAnimationFrame) {{
                    window.requestAnimationFrame(function() {{
                        // 强制重绘
                        document.body.offsetHeight;
                    }});
                }}
            """)
            time.sleep(0.4)  # 增加等待时间让动画有时间执行
        
        # 滚动回顶部，触发最终状态
        self.driver.execute_script("""
            window.scrollTo({ top: 0, behavior: 'auto' });
            window.dispatchEvent(new Event('scroll', { bubbles: true }));
        """)
        time.sleep(1.5)  # 等待动画完成
    
    def wait_for_scroll_animations(self):
        """等待滚动动画初始化并运行"""
        print("等待滚动动画初始化...")
        
        # 检查是否有滚动动画元素
        scroll_animations_ready = self.driver.execute_script("""
            // 查找所有可能有滚动动画的元素
            var scrollElements = document.querySelectorAll('[style*="will-change: transform"], [style*="transform: translateX"]');
            var containerElements = document.querySelectorAll('.framer-zoo4kg-container, [class*="scroll"], [class*="infinite"]');
            
            // 检查是否有动画相关的JavaScript已加载
            var hasMotion = typeof window.motion !== 'undefined' || 
                           typeof window.framerMotion !== 'undefined' ||
                           document.querySelector('script[src*="motion"]') !== null ||
                           document.querySelector('script[src*="framer"]') !== null;
            
            return {
                scrollElements: scrollElements.length,
                containerElements: containerElements.length,
                hasMotion: hasMotion
            };
        """)
        
        print(f"找到 {scroll_animations_ready.get('scrollElements', 0)} 个滚动元素")
        print(f"找到 {scroll_animations_ready.get('containerElements', 0)} 个容器元素")
        print(f"动画库已加载: {scroll_animations_ready.get('hasMotion', False)}")
        
        # 等待动画系统初始化
        for i in range(10):
            animations_running = self.driver.execute_script("""
                // 检查是否有正在运行的CSS动画
                var styleSheets = document.styleSheets;
                var hasKeyframes = false;
                try {
                    for (var i = 0; i < styleSheets.length; i++) {
                        try {
                            var rules = styleSheets[i].cssRules || styleSheets[i].rules;
                            for (var j = 0; j < rules.length; j++) {
                                if (rules[j].type === 7 || rules[j].type === CSSRule.KEYFRAMES_RULE) {
                                    hasKeyframes = true;
                                    break;
                                }
                            }
                        } catch(e) {}
                    }
                } catch(e) {}
                
                // 检查是否有元素正在动画
                var animatedElements = document.querySelectorAll('[style*="animation"]');
                var hasActiveAnimations = animatedElements.length > 0;
                
                return {
                    hasKeyframes: hasKeyframes,
                    animatedElements: animatedElements.length,
                    hasActiveAnimations: hasActiveAnimations
                };
            """)
            
            if animations_running.get('hasActiveAnimations') or animations_running.get('hasKeyframes'):
                print("动画系统已初始化")
                break
            
            time.sleep(0.5)
        
        # 触发滚动动画的初始化
        self.driver.execute_script("""
            // 查找滚动容器
            var scrollContainers = document.querySelectorAll('.framer-zoo4kg-container, section[style*="overflow: hidden"]');
            scrollContainers.forEach(function(container) {
                // 触发resize事件
                var event = new Event('resize', { bubbles: true });
                container.dispatchEvent(event);
                
                // 触发scroll事件
                var scrollEvent = new Event('scroll', { bubbles: true });
                container.dispatchEvent(scrollEvent);
                
                // 触发intersection事件
                var intersectEvent = new Event('intersect', { bubbles: true });
                container.dispatchEvent(intersectEvent);
            });
            
            // 触发requestAnimationFrame来启动动画
            if (window.requestAnimationFrame) {
                requestAnimationFrame(function() {
                    requestAnimationFrame(function() {
                        // 再次触发以确保动画运行
                    });
                });
            }
        """)
        
        time.sleep(3)  # 等待动画启动
    
    def get_full_html(self):
        """使用Selenium获取完整渲染后的HTML"""
        print(f"正在访问: {self.url}")
        self.driver.get(self.url)
        
        # 初始等待页面加载
        print("等待初始页面加载...")
        time.sleep(5)
        
        # 等待所有基础资源加载完成
        self.wait_for_all_resources(max_wait_time=25)
        
        # 等待Framer框架初始化
        self.wait_for_framer_init(max_wait_time=25)
        
        # 等待滚动动画初始化
        self.wait_for_scroll_animations()
        
        # 强制加载所有图片
        self.force_load_all_images()
        
        # 触发滚动动画（先触发一次让动画系统初始化）
        self.trigger_scroll_animations()
        
        # 缓慢滚动页面以触发懒加载
        self.scroll_page_to_trigger_lazy_load()
        
        # 等待滚动动画运行一段时间
        print("等待滚动动画运行...")
        time.sleep(8)  # 给无限滚动动画足够时间运行
        
        # 再次触发滚动动画
        print("再次触发滚动动画...")
        self.trigger_scroll_animations()
        
        # 滚动后再次等待资源加载
        print("等待懒加载内容和动画...")
        time.sleep(5)
        self.wait_for_all_resources(max_wait_time=25)
        
        # 再次强制加载所有图片
        self.force_load_all_images()
        
        # 再次等待滚动动画
        print("等待所有滚动动画完成...")
        self.wait_for_scroll_animations()
        time.sleep(5)
        
        # 等待动画完成
        print("等待所有动画效果完成...")
        time.sleep(5)
        
        # 捕获所有资源URL
        self.capture_all_resource_urls()
        
        # 获取完整HTML
        html = self.driver.page_source
        print(f"HTML内容已获取，长度: {len(html)} 字符")
        
        return html
    
    def download_file(self, url, filepath):
        """下载文件到指定路径"""
        if url in self.downloaded_urls:
            return filepath
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            }
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            # 确保目录存在
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            
            # 保存文件
            with open(filepath, 'wb') as f:
                f.write(response.content)
            
            self.downloaded_urls.add(url)
            print(f"已下载: {url} -> {filepath}")
            return filepath
        except Exception as e:
            print(f"下载失败 {url}: {str(e)}")
            return None
    
    def get_filename_from_url(self, url, default_ext="html"):
        """从URL提取文件名"""
        parsed = urlparse(url)
        path = parsed.path.strip('/')
        
        if not path or path.endswith('/'):
            return f"index.{default_ext}"
        
        filename = os.path.basename(path)
        if not filename or '.' not in filename:
            filename = f"file.{default_ext}"
        
        # 清理文件名
        filename = re.sub(r'[<>:"|?*]', '_', filename)
        return filename
    
    def download_css_and_resources(self, css_url, css_content):
        """下载CSS文件并提取其中的资源（@import, url()等）"""
        # 下载CSS文件
        css_filename = self.get_filename_from_url(css_url, "css")
        css_path = os.path.join(self.output_dir, "css", css_filename)
        css_relative_path = f"css/{css_filename}"
        
        # 处理CSS中的相对URL
        def replace_url(match):
            url = match.group(1).strip('"\'')
            if url.startswith('data:'):
                return match.group(0)  # 保持data URL不变
            if url.startswith('http'):
                absolute_url = url
            else:
                absolute_url = urljoin(css_url, url)
            
            # 下载资源
            parsed = urlparse(absolute_url)
            ext = os.path.splitext(parsed.path)[1] or '.bin'
            
            if ext.lower() in ['.woff', '.woff2', '.ttf', '.otf', '.eot']:
                filename = self.get_filename_from_url(absolute_url, ext[1:])
                filepath = os.path.join(self.output_dir, "fonts", filename)
                resource_path = f"fonts/{filename}"
            elif ext.lower() in ['.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico']:
                filename = self.get_filename_from_url(absolute_url, ext[1:])
                filepath = os.path.join(self.output_dir, "images", filename)
                resource_path = f"images/{filename}"
            else:
                filename = self.get_filename_from_url(absolute_url, "bin")
                filepath = os.path.join(self.output_dir, "assets", filename)
                resource_path = f"assets/{filename}"
            
            self.download_file(absolute_url, filepath)
            return f'url("{resource_path}")'
        
        # 替换所有url()
        css_content = re.sub(r'url\(["\']?([^"\'()]+)["\']?\)', replace_url, css_content)
        
        # 处理@import
        def replace_import(match):
            import_url = match.group(1).strip('"\'').strip()
            if import_url.startswith('http'):
                absolute_url = import_url
            else:
                absolute_url = urljoin(css_url, import_url)
            
            # 下载导入的CSS
            css_filename = self.get_filename_from_url(absolute_url, "css")
            css_path = os.path.join(self.output_dir, "css", css_filename)
            self.download_file(absolute_url, css_path)
            return f'@import url("css/{css_filename}")'
        
        css_content = re.sub(r'@import\s+(?:url\()?["\']?([^"\'()]+)["\']?\)?', replace_import, css_content)
        
        # 保存处理后的CSS
        with open(css_path, 'w', encoding='utf-8') as f:
            f.write(css_content)
        
        return css_relative_path
    
    def download_all_captured_resources(self):
        """下载所有捕获到的资源"""
        print(f"\n开始下载捕获的资源（共 {len(self.all_resource_urls)} 个）...")
        
        for url in self.all_resource_urls:
            try:
                parsed = urlparse(url)
                path = parsed.path.strip('/')
                ext = os.path.splitext(path)[1].lower()
                
                # 确定文件类型和保存路径
                if ext in ['.css']:
                    filename = self.get_filename_from_url(url, "css")
                    filepath = os.path.join(self.output_dir, "css", filename)
                    self.download_file(url, filepath)
                elif ext in ['.js', '.mjs']:
                    filename = self.get_filename_from_url(url, "js")
                    filepath = os.path.join(self.output_dir, "js", filename)
                    self.download_file(url, filepath)
                elif ext in ['.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico', '.avif']:
                    filename = self.get_filename_from_url(url, ext[1:] if ext else "png")
                    filepath = os.path.join(self.output_dir, "images", filename)
                    self.download_file(url, filepath)
                elif ext in ['.woff', '.woff2', '.ttf', '.otf', '.eot']:
                    filename = self.get_filename_from_url(url, ext[1:] if ext else "woff2")
                    filepath = os.path.join(self.output_dir, "fonts", filename)
                    self.download_file(url, filepath)
                else:
                    # 其他资源
                    if path:
                        filename = self.get_filename_from_url(url, "bin")
                        filepath = os.path.join(self.output_dir, "assets", filename)
                        self.download_file(url, filepath)
            except Exception as e:
                print(f"下载资源失败 {url}: {str(e)}")
                continue
    
    def process_html(self, html_content):
        """处理HTML，下载所有资源并更新链接"""
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 处理内联样式（包括@font-face）
        for style_tag in soup.find_all('style'):
            if style_tag.string:
                css_content = style_tag.string
                # 处理@font-face中的字体URL
                def replace_inline_url(match):
                    return self._replace_css_url(match, self.url, 'fonts')
                css_content = re.sub(r'url\(["\']?([^"\'()]+)["\']?\)', replace_inline_url, css_content)
                style_tag.string = css_content
        
        # 下载并替换CSS文件
        for link in soup.find_all('link', rel='stylesheet'):
            if link.get('href'):
                css_url = urljoin(self.url, link['href'])
                css_filename = self.get_filename_from_url(css_url, "css")
                css_path = os.path.join(self.output_dir, "css", css_filename)
                
                # 下载CSS文件
                response = requests.get(css_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=30)
                if response.status_code == 200:
                    css_relative_path = self.download_css_and_resources(css_url, response.text)
                    link['href'] = css_relative_path
    
    def _replace_css_url(self, match, base_url, default_type='images'):
        """辅助函数：替换CSS中的URL"""
        url = match.group(1).strip('"\'')
        if url.startswith('data:') or url.startswith('blob:'):
            return match.group(0)
        
        absolute_url = urljoin(base_url, url)
        parsed = urlparse(absolute_url)
        ext = os.path.splitext(parsed.path)[1].lower()
        
        if ext in ['.woff', '.woff2', '.ttf', '.otf', '.eot']:
            filename = self.get_filename_from_url(absolute_url, ext[1:] if ext else "woff2")
            filepath = os.path.join(self.output_dir, "fonts", filename)
            resource_path = f"fonts/{filename}"
        elif ext in ['.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico']:
            filename = self.get_filename_from_url(absolute_url, ext[1:] if ext else "png")
            filepath = os.path.join(self.output_dir, "images", filename)
            resource_path = f"images/{filename}"
        else:
            filename = self.get_filename_from_url(absolute_url, "bin")
            filepath = os.path.join(self.output_dir, default_type, filename)
            resource_path = f"{default_type}/{filename}"
        
        self.download_file(absolute_url, filepath)
        return f'url("{resource_path}")'
    
    def process_html(self, html_content):
        """处理HTML，下载所有资源并更新链接"""
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 处理内联样式（包括@font-face）
        for style_tag in soup.find_all('style'):
            if style_tag.string:
                css_content = style_tag.string
                # 处理@font-face中的字体URL
                def replace_inline_url(match):
                    return self._replace_css_url(match, self.url, 'fonts')
                css_content = re.sub(r'url\(["\']?([^"\'()]+)["\']?\)', replace_inline_url, css_content)
                style_tag.string = css_content
        
        # 下载并替换CSS文件
        for link in soup.find_all('link', rel='stylesheet'):
            if link.get('href'):
                css_url = urljoin(self.url, link['href'])
                css_filename = self.get_filename_from_url(css_url, "css")
                css_path = os.path.join(self.output_dir, "css", css_filename)
                
                # 下载CSS文件
                response = requests.get(css_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=30)
                if response.status_code == 200:
                    css_relative_path = self.download_css_and_resources(css_url, response.text)
                    link['href'] = css_relative_path
        
        # 下载并替换JavaScript文件和模块（包括modulepreload）
        for link in soup.find_all('link', rel='modulepreload'):
            if link.get('href'):
                js_url = urljoin(self.url, link['href'])
                js_filename = self.get_filename_from_url(js_url, "mjs")
                js_path = os.path.join(self.output_dir, "js", js_filename)
                js_relative_path = f"js/{js_filename}"
                
                self.download_file(js_url, js_path)
                link['href'] = js_relative_path
        
        # 下载并替换JavaScript文件
        for script in soup.find_all('script', src=True):
            js_url = urljoin(self.url, script['src'])
            # 判断是否为模块文件
            if js_url.endswith('.mjs') or script.get('type') == 'module':
                js_filename = self.get_filename_from_url(js_url, "mjs")
            else:
                js_filename = self.get_filename_from_url(js_url, "js")
            js_path = os.path.join(self.output_dir, "js", js_filename)
            js_relative_path = f"js/{js_filename}"
            
            self.download_file(js_url, js_path)
            script['src'] = js_relative_path
        
        # 下载并替换图片
        for img in soup.find_all('img', src=True):
            img_url = urljoin(self.url, img['src'])
            img_filename = self.get_filename_from_url(img_url, "png")
            img_path = os.path.join(self.output_dir, "images", img_filename)
            img_relative_path = f"images/{img_filename}"
            
            self.download_file(img_url, img_path)
            img['src'] = img_relative_path
        
        # 处理背景图片和其他样式中的图片（包括data:image/svg+xml）
        for tag in soup.find_all(style=True):
            style = tag['style']
            url_pattern = r'url\(["\']?([^"\'()]+)["\']?\)'
            def replace_style_url(match):
                url = match.group(1)
                # 处理data URI（data:image/svg+xml等）- 保存为文件
                if url.startswith('data:image/'):
                    # 提取MIME类型和数据
                    mime_match = re.match(r'data:image/([^;]+);base64,(.+)', url)
                    if mime_match:
                        ext = 'png' if mime_match.group(1) == 'png' else 'svg' if 'svg' in mime_match.group(1) else 'jpg'
                        data = mime_match.group(2)
                        # 生成唯一文件名
                        filename = hashlib.md5(data.encode()).hexdigest()[:12] + f'.{ext}'
                        filepath = os.path.join(self.output_dir, "images", filename)
                        try:
                            os.makedirs(os.path.dirname(filepath), exist_ok=True)
                            with open(filepath, 'wb') as f:
                                f.write(base64.b64decode(data))
                            return f'url("images/{filename}")'
                        except:
                            return match.group(0)
                    else:
                        # SVG内联数据（URL编码）
                        svg_match = re.match(r'data:image/svg\+xml[^,]+,(.+)', url)
                        if svg_match:
                            svg_data = html_module.unescape(svg_match.group(1))
                            filename = hashlib.md5(svg_data.encode()).hexdigest()[:12] + '.svg'
                            filepath = os.path.join(self.output_dir, "images", filename)
                            try:
                                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                                with open(filepath, 'w', encoding='utf-8') as f:
                                    f.write(svg_data)
                                return f'url("images/{filename}")'
                            except:
                                return match.group(0)
                        return match.group(0)
                elif url.startswith('data:') or url.startswith('blob:'):
                    return match.group(0)
                absolute_url = urljoin(self.url, url)
                img_filename = self.get_filename_from_url(absolute_url, "png")
                img_path = os.path.join(self.output_dir, "images", img_filename)
                self.download_file(absolute_url, img_path)
                return f'url("images/{img_filename}")'
            
            tag['style'] = re.sub(url_pattern, replace_style_url, style)
        
        # 确保SVG模板区域被保留（#svg-templates区域非常重要，包含所有SVG定义）
        svg_templates = soup.find('div', id='svg-templates')
        if svg_templates:
            # 确保svg-templates容器不会被删除或修改
            # 可以在这里处理SVG内部的图片资源
            print("找到SVG模板区域，保留所有SVG定义")
        
        # 确保所有使用<use>引用的SVG模板都存在
        all_use_tags = soup.find_all('use')
        referenced_svg_ids = set()
        for use_tag in all_use_tags:
            href = use_tag.get('href', '') or use_tag.get('xlink:href', '')
            if href.startswith('#'):
                svg_id = href[1:]  # 移除#
                referenced_svg_ids.add(svg_id)
        
        # 检查所有引用的SVG是否存在于DOM中
        existing_svg_ids = set()
        all_svgs = soup.find_all('svg')
        for svg in all_svgs:
            svg_id = svg.get('id')
            if svg_id:
                existing_svg_ids.add(svg_id)
        
        missing_svgs = referenced_svg_ids - existing_svg_ids
        if missing_svgs:
            print(f"警告: 发现 {len(missing_svgs)} 个引用的SVG未找到，可能未加载")
        
        # 处理favicon和图标
        for link in soup.find_all('link', rel=True):
            rel = link.get('rel', [])
            if isinstance(rel, list):
                rel = ' '.join(rel)
            rel = rel.lower()
            
            if link.get('href') and ('icon' in rel or 'shortcut' in rel or 'apple' in rel):
                icon_url = urljoin(self.url, link['href'])
                
                # 判断文件类型
                ext = os.path.splitext(icon_url)[1].lower()
                if ext in ['.png', '.jpg', '.jpeg', '.svg']:
                    icon_filename = self.get_filename_from_url(icon_url, ext[1:] if ext else "png")
                    icon_path = os.path.join(self.output_dir, "icons", icon_filename)
                    icon_relative_path = f"icons/{icon_filename}"
                else:
                    icon_filename = self.get_filename_from_url(icon_url, "ico")
                    icon_path = os.path.join(self.output_dir, "images", icon_filename)
                    icon_relative_path = f"images/{icon_filename}"
                
                self.download_file(icon_url, icon_path)
                link['href'] = icon_relative_path
        
        # 处理SVG内联图标（仅处理小的图标，保留大的SVG内容）
        svg_count = 0
        for svg in soup.find_all('svg'):
            svg_count += 1
            # 判断是否为图标（根据大小和class）
            classes = svg.get('class', [])
            if isinstance(classes, list):
                classes = ' '.join(classes)
            classes = classes.lower()
            
            # 保存所有SVG作为备份，但只对小图标进行替换
            svg_content = str(svg)
            svg_id = svg.get('id', f"svg_{svg_count}")
            svg_filename = f"{svg_id}.svg"
            svg_path = os.path.join(self.output_dir, "icons", svg_filename)
            
            try:
                os.makedirs(os.path.dirname(svg_path), exist_ok=True)
                with open(svg_path, 'w', encoding='utf-8') as f:
                    f.write(svg_content)
                
                # 只对明确是图标的SVG进行替换（可以根据class判断）
                if 'icon' in classes or svg.find_parent(['a', 'button']) is not None:
                    img_tag = soup.new_tag('img', src=f"icons/{svg_filename}")
                    img_tag['alt'] = svg.get('aria-label', svg.get('title', 'icon'))
                    svg.replace_with(img_tag)
            except Exception as e:
                print(f"保存SVG失败: {str(e)}")
        
        # 处理source标签（响应式图片）
        for source in soup.find_all('source'):
            if source.get('srcset'):
                srcset = source['srcset']
                # 解析srcset（可能包含多个图片）
                urls = re.findall(r'(\S+\.(?:png|jpg|jpeg|gif|webp|svg|avif))', srcset)
                new_srcset_parts = []
                for url in urls:
                    absolute_url = urljoin(self.url, url)
                    filename = self.get_filename_from_url(absolute_url, "png")
                    filepath = os.path.join(self.output_dir, "images", filename)
                    self.download_file(absolute_url, filepath)
                    new_srcset_parts.append(f"images/{filename}")
                source['srcset'] = ', '.join(new_srcset_parts)
        
        return str(soup)
    
    def clone(self):
        """执行完整的克隆流程"""
        try:
            # 启动浏览器
            self.setup_driver()
            
            # 获取完整HTML
            html_content = self.get_full_html()
            
            # 先下载所有捕获的资源
            self.download_all_captured_resources()
            
            # 处理HTML并下载资源
            print("\n正在处理HTML并下载资源...")
            processed_html = self.process_html(html_content)
            
            # 保存处理后的HTML
            html_path = os.path.join(self.output_dir, "index.html")
            with open(html_path, 'w', encoding='utf-8') as f:
                f.write(processed_html)
            
            print(f"\n克隆完成！")
            print(f"输出目录: {os.path.abspath(self.output_dir)}")
            print(f"主HTML文件: {html_path}")
            print(f"已下载资源: {len(self.downloaded_urls)} 个文件")
            
        except Exception as e:
            print(f"克隆过程中出错: {str(e)}")
            import traceback
            traceback.print_exc()
        finally:
            if self.driver:
                self.driver.quit()
                print("浏览器已关闭")

if __name__ == "__main__":
    print("=" * 60)
    print("网站克隆工具 - 开始克隆 https://theo.xyz/")
    print("=" * 60)
    
    # 在这里指定你的chromedriver.exe路径
    chromedriver_path = r"C:\Users\Administrator\Downloads\chromedriver-win64\chromedriver-win64\chromedriver.exe"
    
    try:
        target_url = "https://theo.xyz/"
        cloner = WebsiteCloner(target_url, output_dir="theo_clone", chromedriver_path=chromedriver_path)
        cloner.clone()
        print("\n" + "=" * 60)
        print("克隆任务完成！")
        print("=" * 60)
    except KeyboardInterrupt:
        print("\n\n用户中断了克隆过程")
    except Exception as e:
        print(f"\n\n发生错误: {str(e)}")
        import traceback
        traceback.print_exc()

