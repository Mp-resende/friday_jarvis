"""
Performance profiling and latency tracking.
Monitors tool execution time, API latency, and identifies bottlenecks.
"""

import time
import logging
import sqlite3
from typing import Dict, List, Optional, Callable
from datetime import datetime, timedelta, timezone
from functools import wraps
import json
import os
from timezone_utils import get_now_brasilia_iso

logger = logging.getLogger(__name__)

# Database path for performance metrics
PERF_DB_PATH = os.path.join(os.path.dirname(__file__), "performance.db")


def _utc_cutoff(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) - delta).strftime("%Y-%m-%d %H:%M:%S")


class PerformanceMetrics:
    """Track and analyze performance metrics."""
    
    def __init__(self, db_path: str = PERF_DB_PATH):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """Initialize performance database."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tool_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_name TEXT NOT NULL,
                    execution_time_ms REAL NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    status TEXT DEFAULT 'success',
                    error_message TEXT
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS api_calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    api_name TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    tokens_used INTEGER,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    status TEXT DEFAULT 'success'
                )
            ''')
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Failed to initialize performance DB: {e}")
    
    def record_tool_execution(self, tool_name: str, execution_time_ms: float, 
                             status: str = 'success', error_message: str = None):
        """Record tool execution time (UTC)."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute('''
                INSERT INTO tool_performance (tool_name, execution_time_ms, timestamp, status, error_message)
                VALUES (?, ?, ?, ?, ?)
            ''', (tool_name, execution_time_ms, utc_now, status, error_message))
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to record tool execution: {e}")
        finally:
            if conn:
                conn.close()
    
    def record_api_call(self, api_name: str, latency_ms: float, 
                       tokens_used: int = 0, status: str = 'success'):
        """Record API call latency and token usage (UTC)."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute('''
                INSERT INTO api_calls (api_name, latency_ms, tokens_used, timestamp, status)
                VALUES (?, ?, ?, ?, ?)
            ''', (api_name, latency_ms, tokens_used, utc_now, status))
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to record API call: {e}")
        finally:
            if conn:
                conn.close()
    
    def get_tool_stats(self, tool_name: str, hours: int = 24) -> Dict:
        """Get performance statistics for a specific tool."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(hours=hours))
            
            cursor.execute('''
                SELECT 
                    COUNT(*) as call_count,
                    AVG(execution_time_ms) as avg_time_ms,
                    MIN(execution_time_ms) as min_time_ms,
                    MAX(execution_time_ms) as max_time_ms,
                    SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) as success_count
                FROM tool_performance
                WHERE tool_name = ? AND timestamp > ?
            ''', (tool_name, cutoff_time))
            
            result = cursor.fetchone()
            
            if result[0] == 0:
                return {'message': f'No data for tool "{tool_name}"'}
            
            return {
                'tool_name': tool_name,
                'call_count': result[0],
                'avg_time_ms': round(result[1], 2),
                'min_time_ms': round(result[2], 2),
                'max_time_ms': round(result[3], 2),
                'success_rate': f"{(result[4] / result[0] * 100):.1f}%"
            }
        except Exception as e:
            logger.error(f"Failed to get tool stats: {e}")
            return {}
        finally:
            if conn:
                conn.close()
    
    def get_slowest_tools(self, hours: int = 24, limit: int = 10) -> List[Dict]:
        """Get slowest tools by average execution time."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(hours=hours))
            
            cursor.execute('''
                SELECT 
                    tool_name,
                    AVG(execution_time_ms) as avg_time_ms,
                    COUNT(*) as call_count
                FROM tool_performance
                WHERE timestamp > ?
                GROUP BY tool_name
                ORDER BY avg_time_ms DESC
                LIMIT ?
            ''', (cutoff_time, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'tool': row[0],
                    'avg_time_ms': round(row[1], 2),
                    'calls': row[2]
                })
            
            return results
        except Exception as e:
            logger.error(f"Failed to get slowest tools: {e}")
            return []
        finally:
            if conn:
                conn.close()
    
    def get_api_stats(self, api_name: str, hours: int = 24) -> Dict:
        """Get API call statistics."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(hours=hours))
            
            cursor.execute('''
                SELECT 
                    COUNT(*) as call_count,
                    AVG(latency_ms) as avg_latency_ms,
                    SUM(tokens_used) as total_tokens,
                    MAX(latency_ms) as max_latency_ms
                FROM api_calls
                WHERE api_name = ? AND timestamp > ?
            ''', (api_name, cutoff_time))
            
            result = cursor.fetchone()
            
            if result[0] == 0:
                return {'message': f'No data for API "{api_name}"'}
            
            return {
                'api_name': api_name,
                'call_count': result[0],
                'avg_latency_ms': round(result[1], 2),
                'total_tokens': result[2] or 0,
                'max_latency_ms': round(result[3], 2)
            }
        except Exception as e:
            logger.error(f"Failed to get API stats: {e}")
            return {}
        finally:
            if conn:
                conn.close()
    
    def cleanup_old_records(self, days: int = 30):
        """Remove performance records older than specified days."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(days=days))
            
            cursor.execute('DELETE FROM tool_performance WHERE timestamp < ?', (cutoff_time,))
            cursor.execute('DELETE FROM api_calls WHERE timestamp < ?', (cutoff_time,))
            
            deleted = cursor.rowcount
            conn.commit()
            
            logger.info(f"Cleaned up {deleted} old performance records")
        except Exception as e:
            logger.error(f"Failed to cleanup old records: {e}")
        finally:
            if conn:
                conn.close()


# Global instance
_perf_tracker = PerformanceMetrics()


def track_performance(tool_name: str = None):
    """
    Decorator to track tool execution performance.
    
    Example:
        @track_performance("my_tool")
        async def my_tool():
            ...
    """
    def decorator(func: Callable):
        name = tool_name or func.__name__
        
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                execution_time_ms = (time.time() - start_time) * 1000
                _perf_tracker.record_tool_execution(name, execution_time_ms, 'success')
                return result
            except Exception as e:
                execution_time_ms = (time.time() - start_time) * 1000
                _perf_tracker.record_tool_execution(name, execution_time_ms, 'error', str(e))
                raise
        
        return wrapper
    return decorator


def track_api_call(api_name: str, latency_ms: float, tokens_used: int = 0, status: str = 'success'):
    """Record an API call performance."""
    _perf_tracker.record_api_call(api_name, latency_ms, tokens_used, status)


def get_performance_report(hours: int = 24) -> Dict:
    """Generate a performance report for the last N hours."""
    slowest_tools = _perf_tracker.get_slowest_tools(hours)
    
    return {
        'period_hours': hours,
        'generated_at': get_now_brasilia_iso(),
        'slowest_tools': slowest_tools,
        'gemini_api_stats': _perf_tracker.get_api_stats('gemini-2.5-flash', hours),
        'recommendation': _get_performance_recommendations(slowest_tools)
    }


def _get_performance_recommendations(slowest_tools: List[Dict]) -> List[str]:
    """Generate optimization recommendations based on performance data."""
    recommendations = []
    
    for tool in slowest_tools[:3]:  # Top 3 slowest
        if tool['avg_time_ms'] > 5000:
            recommendations.append(f"Tool '{tool['tool']}' is slow ({tool['avg_time_ms']}ms avg). Consider caching or optimization.")
        
        if tool['calls'] > 100:
            recommendations.append(f"Tool '{tool['tool']}' is called frequently. Implement caching to reduce overhead.")
    
    if not recommendations:
        recommendations.append("All tools performing well!")
    
    return recommendations


if __name__ == "__main__":
    print("Testing performance tracker...")
    tracker = PerformanceMetrics()
    tracker.record_tool_execution("test_tool", 250.5, "success")
    tracker.record_api_call("gemini", 1500.0, 1200, "success")
    print("Stats recorded successfully")
