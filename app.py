from flask import Flask, render_template, request, jsonify
import sys
import os
import time
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import requests
from scipy.signal import argrelextrema
import warnings
import io
import base64

warnings.filterwarnings('ignore')
plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Arial Unicode MS', 'Arial']
plt.rcParams['axes.unicode_minus'] = False

app = Flask(__name__)

class CompletePatternScanner:
    def __init__(self):
        self.base_url = "https://api.gateio.ws/api/v4"
        self.timeframes = ["15m", "1h", "4h", "1d"]
        self.pattern_scores = {
            "对称三角形": 95, "上升三角形": 95, "下降三角形": 95,
            "上升通道": 90, "下降通道": 90, "上升楔形": 85, "下降楔形": 85
        }

    def get_top_symbols(self, limit=20):
        """获取交易量前20的币种"""
        try:
            url = f"{self.base_url}/spot/tickers"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                tickers_data = response.json()
                usdt_pairs = []
                
                for ticker in tickers_data:
                    currency_pair = ticker.get('currency_pair', '')
                    if currency_pair.endswith('_USDT'):
                        quote_volume = float(ticker.get('quote_volume', 0))
                        usdt_pairs.append({
                            'symbol': currency_pair,
                            'quote_volume': quote_volume
                        })
                
                usdt_pairs.sort(key=lambda x: x['quote_volume'], reverse=True)
                return [item['symbol'] for item in usdt_pairs[:limit]]
                
        except Exception as e:
            print(f"获取实时数据失败: {e}")
        
        # 备用币种列表
        return [
            "BTC_USDT", "ETH_USDT", "BNB_USDT", "SOL_USDT", "XRP_USDT",
            "ADA_USDT", "AVAX_USDT", "DOGE_USDT", "DOT_USDT", "LINK_USDT"
        ]

    def get_candle_data(self, symbol="BTC_USDT", interval="15m", limit=200):
        """获取K线数据"""
        try:
            url = f"{self.base_url}/spot/candlesticks"
            params = {
                'currency_pair': symbol,
                'interval': interval,
                'limit': limit
            }
            
            print(f"获取 {symbol} {interval} 数据...")
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                df = self.process_candle_data(data)
                if df is not None and len(df) >= 100:
                    print(f"✅ 获取实时数据成功 ({len(df)}根K线)")
                    return df
            
            print(f"⚠️ 使用模拟数据: {symbol}")
            return self.generate_realistic_data(symbol, interval, limit)
                
        except Exception as e:
            print(f"❌ 获取数据失败: {e}")
            return self.generate_realistic_data(symbol, interval, limit)

    def process_candle_data(self, data):
        """处理K线数据"""
        try:
            processed_data = []
            for candle in data:
                if len(candle) >= 6:
                    timestamp = int(candle[0])
                    close = float(candle[2])
                    high = float(candle[3])
                    low = float(candle[4])
                    open_price = float(candle[5])
                    volume = float(candle[1])
                    
                    processed_data.append({
                        'timestamp': pd.to_datetime(timestamp * 1000),
                        'Open': open_price,
                        'High': high,
                        'Low': low,
                        'Close': close,
                        'Volume': volume
                    })
            
            if not processed_data:
                return None
                
            df = pd.DataFrame(processed_data)
            df.set_index('timestamp', inplace=True)
            return df.sort_index()
            
        except Exception as e:
            print(f"处理数据失败: {e}")
            return None

    def generate_realistic_data(self, symbol, interval, limit=200):
        """生成真实模拟数据"""
        real_prices = {
            "BTC_USDT": 45000, "ETH_USDT": 2500, "BNB_USDT": 320,
            "SOL_USDT": 110, "XRP_USDT": 0.62, "ADA_USDT": 0.48,
            "AVAX_USDT": 40, "DOGE_USDT": 0.08, "DOT_USDT": 7.5,
            "LINK_USDT": 15
        }
        
        base_price = real_prices.get(symbol, 10)
        
        # 根据时间框架设置波动率
        volatility_map = {"15m": 0.003, "1h": 0.008, "4h": 0.015, "1d": 0.025}
        volatility = volatility_map.get(interval, 0.01)
        
        # 生成日期范围
        freq_map = {"15m": "15min", "1h": "H", "4h": "4H", "1d": "D"}
        freq = freq_map.get(interval, "H")
        dates = pd.date_range(end=datetime.now(), periods=limit, freq=freq)
        
        np.random.seed(hash(symbol) % 10000)
        
        prices = [base_price]
        for i in range(1, limit):
            change = np.random.normal(0, volatility)
            new_price = prices[-1] * (1 + change)
            new_price = max(new_price, base_price * 0.1)
            prices.append(new_price)
        
        df_data = []
        for i, date in enumerate(dates):
            close_price = prices[i]
            open_price = prices[i-1] if i > 0 else close_price * 0.99
            high_price = max(open_price, close_price) * (1 + abs(np.random.normal(0, volatility/2)))
            low_price = min(open_price, close_price) * (1 - abs(np.random.normal(0, volatility/2)))
            
            high_price = max(open_price, close_price, high_price)
            low_price = min(open_price, close_price, low_price)
            
            volume = base_price * 1000 * np.random.uniform(0.8, 1.2)
            
            df_data.append({
                'timestamp': date,
                'Open': open_price,
                'High': high_price,
                'Low': low_price,
                'Close': close_price,
                'Volume': volume
            })
        
        df = pd.DataFrame(df_data)
        df.set_index('timestamp', inplace=True)
        return df

    def find_swing_points(self, df, window=5):
        """找到摆动点"""
        if len(df) < window * 2:
            return [], []
        
        highs = df['High'].values
        lows = df['Low'].values
        
        high_indices = argrelextrema(highs, np.greater, order=window)[0]
        low_indices = argrelextrema(lows, np.less, order=window)[0]
        
        swing_highs = []
        swing_lows = []
        
        # 取最近的2-3个摆动点
        for idx in high_indices[-3:]:
            if idx < len(highs):
                swing_highs.append((idx, highs[idx]))
        
        for idx in low_indices[-3:]:
            if idx < len(lows):
                swing_lows.append((idx, lows[idx]))
        
        return swing_highs[-2:], swing_lows[-2:]  # 只返回最近2个

    def detect_triangle_pattern(self, swing_highs, swing_lows, dates_num):
        """检测三角形形态"""
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return None, None
        
        # 计算高点趋势线
        high_slope = (swing_highs[-1][1] - swing_highs[-2][1]) / (swing_highs[-1][0] - swing_highs[-2][0])
        # 计算低点趋势线  
        low_slope = (swing_lows[-1][1] - swing_lows[-2][1]) / (swing_lows[-1][0] - swing_lows[-2][0])
        
        pattern_data = {
            'high_points': swing_highs,
            'low_points': swing_lows,
            'high_slope': high_slope,
            'low_slope': low_slope
        }
        
        # 对称三角形 - 高点下降，低点上升
        if high_slope < -0.0001 and low_slope > 0.0001:
            return "对称三角形", pattern_data
        
        # 上升三角形 - 水平阻力
        elif abs(high_slope) < 0.00005 and low_slope > 0.0001:
            return "上升三角形", pattern_data
        
        # 下降三角形 - 水平支撑  
        elif high_slope < -0.0001 and abs(low_slope) < 0.00005:
            return "下降三角形", pattern_data
        
        return None, None

    def detect_channel_pattern(self, swing_highs, swing_lows, dates_num):
        """检测通道形态"""
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return None, None
        
        high_slope = (swing_highs[-1][1] - swing_highs[-2][1]) / (swing_highs[-1][0] - swing_highs[-2][0])
        low_slope = (swing_lows[-1][1] - swing_lows[-2][1]) / (swing_lows[-1][0] - swing_lows[-2][0])
        
        # 检查平行性
        slope_diff = abs(high_slope - low_slope)
        
        pattern_data = {
            'high_points': swing_highs,
            'low_points': swing_lows,
            'high_slope': high_slope,
            'low_slope': low_slope
        }
        
        # 上升通道
        if high_slope > 0.0001 and low_slope > 0.0001 and slope_diff < 0.0002:
            return "上升通道", pattern_data
        
        # 下降通道
        elif high_slope < -0.0001 and low_slope < -0.0001 and slope_diff < 0.0002:
            return "下降通道", pattern_data
        
        return None, None

    def detect_all_patterns(self, df):
        """检测所有形态"""
        if df is None or len(df) < 100:
            return "数据不足", 0, [], []
        
        swing_highs, swing_lows = self.find_swing_points(df)
        
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return "摆动点不足", 0, swing_highs, swing_lows
        
        dates_num = mdates.date2num(df.index.to_pydatetime())
        
        patterns = []
        
        # 三角形检测
        triangle, tri_data = self.detect_triangle_pattern(swing_highs, swing_lows, dates_num)
        if triangle:
            patterns.append((triangle, self.pattern_scores.get(triangle, 80), tri_data))
        
        # 通道检测
        channel, ch_data = self.detect_channel_pattern(swing_highs, swing_lows, dates_num)
        if channel:
            patterns.append((channel, self.pattern_scores.get(channel, 75), ch_data))
        
        if patterns:
            best_pattern = max(patterns, key=lambda x: x[1])
            return best_pattern[0], best_pattern[1], swing_highs, swing_lows, best_pattern[2]
        
        return "未发现明显形态", 0, swing_highs, swing_lows, None

    def create_chart_image(self, df, symbol, interval, pattern_type, pattern_score, swing_highs, swing_lows, pattern_data):
        """创建图表并返回base64图片"""
        try:
            fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), gridspec_kw={'height_ratios': [3, 1]})
            
            # 绘制K线
            dates = df.index
            dates_num = mdates.date2num(dates.to_pydatetime())
            
            for i in range(len(dates)):
                date_num = dates_num[i]
                open_val = df['Open'].iloc[i]
                high_val = df['High'].iloc[i]
                low_val = df['Low'].iloc[i]
                close_val = df['Close'].iloc[i]
                
                color = 'green' if close_val >= open_val else 'red'
                
                # 绘制影线
                ax1.plot([date_num, date_num], [low_val, high_val], color='black', linewidth=0.8, alpha=0.7)
                
                # 绘制实体
                body_bottom = min(open_val, close_val)
                body_top = max(open_val, close_val)
                body_height = body_top - body_bottom
                
                if body_height > 0:
                    width = (dates_num[-1] - dates_num[0]) / len(dates_num) * 0.7
                    rect = plt.Rectangle((date_num - width/2, body_bottom), width, body_height, 
                                       facecolor=color, alpha=0.7, edgecolor='black')
                    ax1.add_patch(rect)
            
            # 标注摆动点
            for idx, price in swing_highs:
                if idx < len(dates_num):
                    ax1.plot(dates_num[idx], price, 'v', color='red', markersize=8, alpha=0.8)
            
            for idx, price in swing_lows:
                if idx < len(dates_num):
                    ax1.plot(dates_num[idx], price, '^', color='blue', markersize=8, alpha=0.8)
            
            # 绘制趋势线
            if pattern_data and pattern_type != "未发现明显形态":
                self.draw_trend_lines(ax1, dates_num, pattern_data)
            
            # 绘制成交量
            volumes = df['Volume'].values
            for i in range(len(dates)):
                date_num = dates_num[i]
                volume = volumes[i]
                color = 'green' if df['Close'].iloc[i] >= df['Open'].iloc[i] else 'red'
                
                width = (dates_num[-1] - dates_num[0]) / len(dates_num) * 0.7
                ax2.bar(date_num, volume, color=color, alpha=0.7, width=width)
            
            # 设置标题和样式
            title = f"{symbol} - {interval}\n{pattern_type} (置信度: {pattern_score}%)"
            ax1.set_title(title, fontsize=14, fontweight='bold', pad=20)
            ax1.set_ylabel('价格 (USDT)', fontsize=12)
            ax2.set_ylabel('成交量', fontsize=12)
            
            # 设置坐标轴
            price_min = df['Low'].min()
            price_max = df['High'].max()
            price_range = price_max - price_min
            ax1.set_ylim(price_min - price_range * 0.05, price_max + price_range * 0.05)
            
            volume_max = volumes.max()
            ax2.set_ylim(0, volume_max * 1.1)
            
            # 设置日期格式
            date_format = mdates.DateFormatter('%m-%d %H:%M')
            ax1.xaxis.set_major_formatter(date_format)
            ax2.xaxis.set_major_formatter(date_format)
            
            ax1.grid(True, alpha=0.3)
            ax2.grid(True, alpha=0.3)
            
            plt.xticks(rotation=45)
            plt.tight_layout()
            
            # 转换为base64
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
            buf.seek(0)
            image_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
            plt.close()
            
            return image_base64
            
        except Exception as e:
            print(f"图表创建失败: {e}")
            return None

    def draw_trend_lines(self, ax, dates_num, pattern_data):
        """绘制趋势线"""
        try:
            high_points = pattern_data['high_points']
            low_points = pattern_data['low_points']
            
            # 绘制高点趋势线
            if len(high_points) >= 2:
                x_high = [dates_num[high_points[0][0]], dates_num[high_points[1][0]]]
                y_high = [high_points[0][1], high_points[1][1]]
                ax.plot(x_high, y_high, 'r-', linewidth=2, alpha=0.8, label='阻力线')
            
            # 绘制低点趋势线
            if len(low_points) >= 2:
                x_low = [dates_num[low_points[0][0]], dates_num[low_points[1][0]]]
                y_low = [low_points[0][1], low_points[1][1]]
                ax.plot(x_low, y_low, 'g-', linewidth=2, alpha=0.8, label='支撑线')
            
            ax.legend()
                
        except Exception as e:
            print(f"绘制趋势线失败: {e}")

# 创建扫描器实例
scanner = CompletePatternScanner()

@app.route('/')
def index():
    """主页面"""
    return render_template('index.html')

@app.route('/get_symbols')
def get_symbols():
    """获取币种列表"""
    symbols = scanner.get_top_symbols(20)
    return jsonify({'symbols': symbols})

@app.route('/scan', methods=['POST'])
def scan():
    """执行扫描"""
    try:
        data = request.json
        symbol = data.get('symbol', 'BTC_USDT')
        interval = data.get('interval', '1h')
        kline_count = int(data.get('kline_count', 200))
        
        print(f"开始扫描: {symbol} {interval}")
        
        # 获取数据
        df = scanner.get_candle_data(symbol, interval, kline_count)
        
        # 检测形态
        pattern_type, pattern_score, swing_highs, swing_lows, pattern_data = scanner.detect_all_patterns(df)
        
        # 生成图表
        chart_image = None
        if pattern_score > 0:
            chart_image = scanner.create_chart_image(
                df, symbol, interval, pattern_type, pattern_score, 
                swing_highs, swing_lows, pattern_data
            )
        
        result = {
            'success': True,
            'symbol': symbol,
            'interval': interval,
            'pattern_type': pattern_type,
            'pattern_score': pattern_score,
            'current_price': df['Close'].iloc[-1] if df is not None else 0,
            'price_change': self.calculate_price_change(df) if df is not None else 0,
            'swing_highs_count': len(swing_highs),
            'swing_lows_count': len(swing_lows),
            'chart_image': chart_image,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })

def calculate_price_change(self, df):
    """计算价格变化"""
    if df is None or len(df) < 2:
        return 0
    current_price = df['Close'].iloc[-1]
    previous_price = df['Close'].iloc[-2]
    return ((current_price - previous_price) / previous_price) * 100

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)