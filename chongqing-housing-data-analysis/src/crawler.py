"""
重庆二手房数据分析 —— crawler.py
说明：数据库口令已改为从环境变量 DB_PASSWORD 读取，仓库内不含任何凭证。
"""
import time
import os
import random
import logging
import re
import pymysql
import threading
from parsel import Selector
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from datetime import date, datetime

# ====================== 数据库配置 ======================
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": os.environ.get("DB_PASSWORD", ""),
    "database": "cq_fang_house",
    "charset": "utf8mb4"
}
DIST_MAP = {
    "yuzhong": "渝中区",

}
SLEEP_MIN = 10
SLEEP_MAX = 15
BASE_URL = "https://chongqing.anjuke.com/sale"
MAX_THREAD = 3  # 最大并发线程，建议3-4，过高容易封号
global_lock = threading.Lock()
incr_total = 0
full_total = 0

# =========================================================================
# 日志双输出
logging.basicConfig(
    filename="anjuke_crawl.log",
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    encoding="utf-8"
)
console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
logging.getLogger().addHandler(console_handler)

# 本地加载驱动
def init_driver():
    chrome_opt = Options()
    chrome_opt.add_argument("--disable-blink-features=AutomationControlled")
    chrome_opt.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_opt.add_experimental_option("useAutomationExtension", False)
    chrome_opt.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
    service = Service("./chromedriver.exe")
    driver = webdriver.Chrome(service=service, options=chrome_opt)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    driver.set_page_load_timeout(30)
    return driver

# 数据库连接
def db_conn():
    return pymysql.connect(**DB_CONFIG)

# 爬虫日志表
def write_crawl_log(crawl_type, start_dt, end_dt, add_num, status, remark=""):
    conn = db_conn()
    cur = conn.cursor()
    sql = """
        INSERT INTO crawl_log(crawl_type, start_time, end_time, add_count, status, remark)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    cur.execute(sql, (crawl_type, start_dt, end_dt, add_num, status, remark))
    conn.commit()
    cur.close()
    conn.close()

# 清洗函数：仅过滤脏数据，不做业务去重
def clean_row(row):
    district_code, community, total_price, unit_price = row
    comm = community.strip()
    if not comm or total_price <= 0 or unit_price <= 0:
        return None
    return row

# 批量插入通用函数，无IGNORE，全部插入
def batch_insert(data_list):
    if not data_list:
        return 0
    valid = []
    for r in data_list:
        cr = clean_row(r)
        if cr:
            valid.append(cr)
    if not valid:
        return 0

    conn = None
    cur = None
    cnt = 0
    try:
        conn = db_conn()
        cur = conn.cursor()
        insert_sql = """
            INSERT INTO house_data
            (district_code, community, total_price, unit_price)
            VALUES (%s, %s, %s, %s)
        """
        batch_size = 30
        for i in range(0, len(valid), batch_size):
            chunk = valid[i:i + batch_size]
            cur.executemany(insert_sql, chunk)
            cnt += cur.rowcount
            conn.commit()
    except Exception as e:
        logging.error(f"入库异常：{str(e)}")
        if conn:
            conn.rollback()
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()
    return cnt

# 单页抓取
def parse_page(driver, dist_pinyin, dist_name, page):
    time.sleep(random.uniform(SLEEP_MIN, SLEEP_MAX))
    url = f"{BASE_URL}/{dist_pinyin}/p{page}/"
    page_data = []
    try:
        driver.get(url)
        driver.refresh()
        time.sleep(10)
        html = driver.page_source
        sel = Selector(html)
        house_list = sel.xpath('//div[@class="property-content"]')
        logging.info(f"{dist_name}第{page}页，匹配房源数：{len(house_list)}")
        for house in house_list:
            community = house.xpath('.//p[@class="property-content-info-comm-name"]/text()').get("").strip()
            total_raw = house.xpath('.//span[@class="property-price-total-num"]/text()').get("0")
            total_match = re.search(r"\d+\.?\d*", total_raw)
            total_price = float(total_match.group()) if total_match else 0.0
            unit_raw = house.xpath('.//p[@class="property-price-average"]/text()').get("0")
            unit_match = re.search(r"\d+", unit_raw)
            unit_price = int(unit_match.group()) if unit_match else 0
            page_data.append((dist_pinyin, community, total_price, unit_price))
        logging.info(f"成功采集 {dist_name} 第{page}页，共{len(page_data)}条房源")
        return page_data
    except Exception as e:
        logging.error(f"页面抓取失败 {url} 错误：{str(e)}")
        return []

# ====================== 多线程任务函数 ======================
# 增量线程任务：爬前3页，入库前查库去重
def incr_task(pinyin, name):
    global incr_total
    driver = init_driver()
    add_dist = 0
    print(f"[增量线程启动] {name}")
    try:
        for p in range(1, 4):
            rows = parse_page(driver, pinyin, name, p)
            new_rows = []
            conn_check = db_conn()
            cur_check = conn_check.cursor()
            for item in rows:
                dc, comm, tp, up = item
                check_sql = """
                    SELECT 1 FROM house_data
                    WHERE district_code=%s AND community=%s AND total_price=%s AND unit_price=%s LIMIT 1
                """
                try:
                    cur_check.execute(check_sql, (dc, comm, tp, up))
                    res = cur_check.fetchone()
                    if res is None:
                        new_rows.append(item)
                except Exception as e:
                    logging.error(f"增量查询重复异常 {item} : {str(e)}")
                    continue
            cur_check.close()
            conn_check.close()
            add = batch_insert(new_rows)
            add_dist += add
            print(f"[{name}] 第{p}页 抓取{len(rows)}条，新增{add}条")
    finally:
        driver.quit()
    with global_lock:
        incr_total += add_dist
    print(f"[增量线程结束] {name} 完成，本区县新增{add_dist}条")

# 全量线程任务：爬50页，不比对直接全量入库
def full_task(pinyin, name):
    global full_total
    driver = init_driver()
    add_dist = 0
    print(f"[全量线程启动] {name}")
    try:
        for p in range(1, 51):
            rows = parse_page(driver, pinyin, name, p)
            if len(rows) == 0:
                print(f"[{name}]第{p}页无房源，停止该区县采集")
                break
            add = batch_insert(rows)
            add_dist += add
            print(f"[{name}] 第{p}页 抓取{len(rows)}条，入库{add}条")
    finally:
        driver.quit()
    with global_lock:
        full_total += add_dist
    print(f"[全量线程结束] {name} 完成，本区县入库{add_dist}条")

# ====================== 多线程入口函数 ======================
# 多线程增量（爬前3页，数据库比对去重）
def incremental_crawl():
    global incr_total
    incr_total = 0
    start = datetime.now()
    print(f"==== 多线程增量采集启动，最大并发{MAX_THREAD} ====")
    dist_list = list(DIST_MAP.items())
    threads = []
    idx = 0
    while idx < len(dist_list):
        # 控制并发数量
        while len(threads) >= MAX_THREAD:
            for t in threads.copy():
                if not t.is_alive():
                    threads.remove(t)
            time.sleep(0.3)
        pin, name = dist_list[idx]
        t = threading.Thread(target=incr_task, args=(pin, name))
        t.start()
        threads.append(t)
        idx += 1
    # 等待所有线程结束
    for t in threads:
        t.join()
    end = datetime.now()
    write_crawl_log("multi_incr", start, end, incr_total, "success", "多线程增量，库内比对去重")
    print(f"\n✅ 全部区县增量完成，本次全局新增{incr_total}套房源")

# 多线程全量（强制50页，不比对直接入库不去重）
def full_crawl():
    global full_total
    full_total = 0
    start = datetime.now()
    print(f"==== 多线程全量采集启动，最大并发{MAX_THREAD} ====")
    dist_list = list(DIST_MAP.items())
    threads = []
    idx = 0
    while idx < len(dist_list):
        while len(threads) >= MAX_THREAD:
            for t in threads.copy():
                if not t.is_alive():
                    threads.remove(t)
            time.sleep(0.3)
        pin, name = dist_list[idx]
        t = threading.Thread(target=full_task, args=(pin, name))
        t.start()
        threads.append(t)
        idx += 1
    for t in threads:
        t.join()
    end = datetime.now()
    write_crawl_log("multi_full", start, end, full_total, "success", "多线程全量，直接入库不去重")
    print(f"\n✅ 全部区县全量完成，本次全局入库{full_total}套房源明细")

if __name__ == "__main__":
    # 日常定期更新用：多线程增量（自动比对数据库，只加新房源不重复）
    incremental_crawl()
    # 首次完整采集用：多线程全量（强制50页，全部直接入库）
    #full_crawl()
