"""
Usage analytics and pattern analysis.
Tracks tool usage, peak times, and generates insights.
"""

import sqlite3
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from collections import Counter
from timezone_utils import get_now_brasilia_iso, to_brasilia_tz

logger = logging.getLogger(__name__)

ANALYTICS_DB_PATH = os.path.join(os.path.dirname(__file__), "analytics.db")


def _utc_cutoff(delta: timedelta) -> str:
    """Retorna cutoff em UTC no mesmo formato de CURRENT_TIMESTAMP do SQLite."""
    return (datetime.now(timezone.utc) - delta).strftime("%Y-%m-%d %H:%M:%S")


def _parse_utc_to_brasilia(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    return to_brasilia_tz(dt)


class UsageAnalytics:
    """Track and analyze tool usage patterns."""
    
    def __init__(self, db_path: str = ANALYTICS_DB_PATH):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """Initialize analytics database."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tool_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_name TEXT NOT NULL,
                    user_input TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    execution_time_ms REAL,
                    success INTEGER DEFAULT 1
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS user_interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    interaction_type TEXT,
                    count INTEGER,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Failed to initialize analytics DB: {e}")
    
    def log_tool_usage(self, tool_name: str, user_input: str = None, 
                      execution_time_ms: float = 0, success: bool = True):
        """Log a tool usage event (UTC)."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute('''
                INSERT INTO tool_usage (tool_name, user_input, timestamp, execution_time_ms, success)
                VALUES (?, ?, ?, ?, ?)
            ''', (tool_name, user_input, utc_now, execution_time_ms, 1 if success else 0))
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to log tool usage: {e}")
        finally:
            if conn:
                conn.close()
    
    def get_most_used_tools(self, hours: int = 24, limit: int = 10) -> List[Dict]:
        """Get most frequently used tools."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(hours=hours))
            
            cursor.execute('''
                SELECT 
                    tool_name,
                    COUNT(*) as usage_count,
                    AVG(execution_time_ms) as avg_time_ms,
                    SUM(CASE WHEN success=1 THEN 1 ELSE 0 END) as success_count
                FROM tool_usage
                WHERE timestamp > ?
                GROUP BY tool_name
                ORDER BY usage_count DESC
                LIMIT ?
            ''', (cutoff_time, limit))
            
            results = []
            for row in cursor.fetchall():
                success_rate = (row[3] / row[1] * 100) if row[1] > 0 else 0
                results.append({
                    'tool': row[0],
                    'usage_count': row[1],
                    'avg_time_ms': round(row[2], 2) if row[2] else 0,
                    'success_rate': f"{success_rate:.1f}%"
                })
            
            return results
        except Exception as e:
            logger.error(f"Failed to get most used tools: {e}")
            return []
        finally:
            if conn:
                conn.close()
    
    def get_peak_hours(self, days: int = 7) -> List[Dict]:
        """Identify peak usage hours (converted to Brasília timezone)."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(days=days))
            
            cursor.execute('''
                SELECT timestamp
                FROM tool_usage
                WHERE timestamp > ?
            ''', (cutoff_time,))
            
            counts = Counter()
            for (ts,) in cursor.fetchall():
                dt = _parse_utc_to_brasilia(ts)
                if dt:
                    counts[f"{dt.hour:02d}:00"] += 1
            
            return [{'hour': hour, 'usage_count': count} for hour, count in counts.most_common(10)]
        except Exception as e:
            logger.error(f"Failed to get peak hours: {e}")
            return []
        finally:
            if conn:
                conn.close()
    
    def get_peak_days(self, weeks: int = 4) -> List[Dict]:
        """Identify peak usage days (converted to Brasília timezone)."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(weeks=weeks))
            
            cursor.execute('''
                SELECT timestamp
                FROM tool_usage
                WHERE timestamp > ?
            ''', (cutoff_time,))
            
            days_map = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
            counts = Counter()
            for (ts,) in cursor.fetchall():
                dt = _parse_utc_to_brasilia(ts)
                if dt:
                    counts[days_map[dt.weekday()]] += 1
            
            return [{'day': day, 'usage_count': count} for day, count in counts.most_common()]
        except Exception as e:
            logger.error(f"Failed to get peak days: {e}")
            return []
        finally:
            if conn:
                conn.close()
    
    def get_usage_trends(self, days: int = 30) -> List[Dict]:
        """Get daily usage trends (converted to Brasília timezone)."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(days=days))
            
            cursor.execute('''
                SELECT timestamp
                FROM tool_usage
                WHERE timestamp > ?
            ''', (cutoff_time,))
            
            counts = Counter()
            for (ts,) in cursor.fetchall():
                dt = _parse_utc_to_brasilia(ts)
                if dt:
                    counts[dt.strftime("%Y-%m-%d")] += 1
            
            return [{'date': date_str, 'usage_count': counts[date_str]} for date_str in sorted(counts)]
        except Exception as e:
            logger.error(f"Failed to get usage trends: {e}")
            return []
        finally:
            if conn:
                conn.close()
    
    def get_user_preferences(self) -> Dict:
        """Derive user preferences from usage patterns."""
        most_used = self.get_most_used_tools(hours=168)  # Last week
        peak_hours = self.get_peak_hours(days=7)
        peak_days = self.get_peak_days(weeks=4)
        peak_hour = peak_hours[0] if peak_hours else None
        peak_day = peak_days[0] if peak_days else None
        
        preferences = {
            'favorite_tools': [t['tool'] for t in most_used[:5]],
            'most_active_hour': peak_hour['hour'] if peak_hour else 'Unknown',
            'most_active_day': peak_day['day'] if peak_day else 'Unknown',
            'typical_usage_pattern': 'High' if len(most_used) > 5 else 'Moderate' if len(most_used) > 0 else 'Low'
        }
        
        return preferences
    
    def cleanup_old_data(self, days: int = 90):
        """Remove analytics data older than specified days."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cutoff_time = _utc_cutoff(timedelta(days=days))
            
            cursor.execute('DELETE FROM tool_usage WHERE timestamp < ?', (cutoff_time,))
            deleted = cursor.rowcount
            
            conn.commit()
            
            logger.info(f"Cleaned up {deleted} old analytics records")
        except Exception as e:
            logger.error(f"Failed to cleanup old data: {e}")
        finally:
            if conn:
                conn.close()


# Global instance
_analytics = UsageAnalytics()


def log_usage(tool_name: str, user_input: str = None, execution_time_ms: float = 0, success: bool = True):
    """Log tool usage."""
    _analytics.log_tool_usage(tool_name, user_input, execution_time_ms, success)


def get_usage_report(days: int = 7) -> Dict:
    """Generate a comprehensive usage report."""
    return {
        'generated_at': get_now_brasilia_iso(),
        'period_days': days,
        'most_used_tools': _analytics.get_most_used_tools(hours=days*24, limit=10),
        'peak_hours': _analytics.get_peak_hours(days=days),
        'peak_days': _analytics.get_peak_days(weeks=1),
        'usage_trends': _analytics.get_usage_trends(days=days),
        'user_preferences': _analytics.get_user_preferences(),
        'insights': _generate_insights(_analytics)
    }


def _generate_insights(analytics: UsageAnalytics) -> List[str]:
    """Generate actionable insights from usage data."""
    insights = []
    
    most_used = analytics.get_most_used_tools(hours=168)
    if most_used:
        insights.append(f"Your favorite tool is '{most_used[0]['tool']}' (used {most_used[0]['usage_count']} times this week)")
    
    peak_hour = analytics.get_peak_hours(days=7)[0] if analytics.get_peak_hours() else None
    if peak_hour and peak_hour['usage_count'] > 10:
        insights.append(f"Most active around {peak_hour['hour']} with {peak_hour['usage_count']} interactions")
    
    prefs = analytics.get_user_preferences()
    insights.append(f"Usage pattern: {prefs['typical_usage_pattern']}")
    
    return insights


if __name__ == "__main__":
    print("Testing analytics...")
    analytics = UsageAnalytics()
    analytics.log_tool_usage("test_tool", "test input", 100.0, True)
    print("Usage logged successfully")
