// 无限滚动动画脚本
(function() {
    'use strict';
    
    let animationId = null;
    let initialized = false;
    
    function initInfiniteScroll() {
        if (initialized) return;
        
        // 查找滚动容器 - 优先查找 framer-zoo4kg-container
        let container = document.querySelector('.framer-zoo4kg-container');
        let section = null;
        let ul = null;
        
        if (container) {
            section = container.querySelector('section');
            ul = section ? section.querySelector('ul') : null;
        } else {
            // 如果找不到，尝试查找包含 section 的容器
            section = document.querySelector('section[style*="overflow: hidden"], section[style*="mask-image"]');
            if (section) {
                ul = section.querySelector('ul[style*="transform"]');
                if (!ul) {
                    ul = section.querySelector('ul');
                }
            }
        }
        
        if (ul && !ul.dataset.scrollInitialized) {
            startScrollAnimation(ul, section || container);
            initialized = true;
        }
    }
    
    function startScrollAnimation(ul, container) {
        // 标记为已初始化
        ul.dataset.scrollInitialized = 'true';
        
        // 获取所有原始列表项（排除已克隆的）
        const originalItems = Array.from(ul.querySelectorAll('li:not([aria-hidden="true"])'));
        if (originalItems.length === 0) {
            // 如果没有找到，尝试所有项
            const allItems = Array.from(ul.querySelectorAll('li'));
            if (allItems.length === 0) return;
            startAnimationWithItems(ul, allItems);
            return;
        }
        
        startAnimationWithItems(ul, originalItems);
    }
    
    function startAnimationWithItems(ul, items) {
        // 如果已经有克隆项，先移除
        const existingClones = ul.querySelectorAll('li[aria-hidden="true"][data-cloned="true"]');
        existingClones.forEach(clone => clone.remove());
        
        // 克隆列表项以实现无缝循环
        const cloneItems = items.map(item => {
            const clone = item.cloneNode(true);
            clone.setAttribute('aria-hidden', 'true');
            clone.setAttribute('data-cloned', 'true');
            clone.style.willChange = 'transform';
            return clone;
        });
        
        // 将克隆项添加到列表末尾
        cloneItems.forEach(clone => ul.appendChild(clone));
        
        // 计算总宽度
        function calculateWidth() {
            let totalWidth = 0;
            items.forEach((item, index) => {
                const rect = item.getBoundingClientRect();
                // 获取 gap 值，默认 80px
                const gap = 80;
                totalWidth += rect.width + (index < items.length - 1 ? gap : 0);
            });
            return totalWidth;
        }
        
        let totalWidth = calculateWidth();
        
        // 设置初始位置
        let currentPosition = 0;
        const speed = 0.5; // 滚动速度 (px per frame)，对应 speed:70 的配置
        
        // 动画函数
        function animate() {
            currentPosition -= speed;
            
            // 当滚动到原始内容宽度时，重置位置以实现无缝循环
            if (Math.abs(currentPosition) >= totalWidth) {
                currentPosition = 0;
            }
            
            // 应用变换
            ul.style.transform = `translateX(${currentPosition}px)`;
            
            // 继续动画
            animationId = requestAnimationFrame(animate);
        }
        
        // 启动动画
        animationId = requestAnimationFrame(animate);
        
        // 处理窗口大小变化
        let resizeTimer;
        const resizeHandler = () => {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(() => {
                // 重新计算宽度
                totalWidth = calculateWidth();
            }, 250);
        };
        
        window.addEventListener('resize', resizeHandler);
        
        // 处理页面可见性变化（暂停/恢复动画）
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) {
                if (animationId) {
                    cancelAnimationFrame(animationId);
                    animationId = null;
                }
            } else {
                if (!animationId) {
                    animationId = requestAnimationFrame(animate);
                }
            }
        });
    }
    
    // 等待 DOM 加载完成
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => {
            initInfiniteScroll();
            // 延迟初始化，确保所有内容都已渲染
            setTimeout(initInfiniteScroll, 100);
            setTimeout(initInfiniteScroll, 500);
            setTimeout(initInfiniteScroll, 1000);
        });
    } else {
        // DOM 已经加载完成
        initInfiniteScroll();
        setTimeout(initInfiniteScroll, 100);
        setTimeout(initInfiniteScroll, 500);
        setTimeout(initInfiniteScroll, 1000);
    }
    
    // 监听动态内容加载
    if (window.MutationObserver) {
        const observer = new MutationObserver(() => {
            if (!initialized) {
                initInfiniteScroll();
            }
        });
        
        observer.observe(document.body, {
            childList: true,
            subtree: true
        });
    }
})();

