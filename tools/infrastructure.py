import logging
from tools._lk import function_tool, RunContext
from tools.base import (
    _INFRA_MODULES_AVAILABLE,
    run_health_check,
    get_health_status as base_get_health_status,
    get_performance_report,
    get_usage_report,
    get_cache_stats
)

@function_tool()
async def get_health_status(context: RunContext) -> str: # type: ignore
    """
    Get the health status of all system services.
    Reports on: SQLite, Gemini API, Qdrant, Notion, Spotify, and Telegram.
    """
    try:
        if not _INFRA_MODULES_AVAILABLE:
            return "Infrastructure modules not available. Cannot check health status."
        
        status_report = await run_health_check()
        overall = status_report.get('overall_status', 'unknown')
        services = status_report.get('services', {})
        alerts = status_report.get('alerts', [])
        
        report = f"**System Health Status: {overall.upper()}**\n\n"
        for service_name, service_info in services.items():
            status = service_info.get('status', 'unknown')
            response_time = service_info.get('response_time_ms', 0)
            error = service_info.get('error')
            
            icon = "✅" if status == "healthy" else "⚠️" if status == "degraded" else "❌"
            report += f"{icon} **{service_name}**: {status}"
            if response_time > 0:
                report += f" ({response_time:.0f}ms)"
            if error:
                report += f" - {error}"
            report += "\n"
        
        if alerts:
            report += "\n**Alerts:**\n"
            report += "\n".join(alerts)
        return report
    except Exception as e:
        logging.error(f"Error getting health status: {e}")
        return f"Failed to get health status: {str(e)}"

@function_tool()
async def get_performance_stats(context: RunContext) -> str: # type: ignore
    """
    Get performance statistics for the last 24 hours.
    """
    try:
        if not _INFRA_MODULES_AVAILABLE:
            return "Infrastructure modules not available. Cannot get performance stats."
        
        report = get_performance_report(hours=24)
        output = f"**Performance Report (Last 24 Hours)**\n\n"
        
        slowest = report.get('slowest_tools', [])
        if slowest:
            output += "**Slowest Tools:**\n"
            for tool in slowest[:5]:
                output += f"- {tool['tool']}: {tool['avg_time_ms']}ms avg ({tool['calls']} calls)\n"
        
        gemini_stats = report.get('gemini_api_stats', {})
        if gemini_stats:
            output += f"\n**Gemini API:**\n"
            output += f"- Calls: {gemini_stats.get('call_count', 0)}\n"
            output += f"- Avg Latency: {gemini_stats.get('avg_latency_ms', 0):.0f}ms\n"
            output += f"- Total Tokens: {gemini_stats.get('total_tokens', 0):,}\n"
        
        recommendations = report.get('recommendation', [])
        if recommendations:
            output += f"\n**Recommendations:**\n"
            output += "\n".join(f"• {r}" for r in recommendations)
        return output
    except Exception as e:
        logging.error(f"Error getting performance stats: {e}")
        return f"Failed to get performance stats: {str(e)}"

@function_tool()
async def get_usage_analytics(context: RunContext, days: int = 7) -> str: # type: ignore
    """
    Get usage analytics for the last N days.
    """
    try:
        if not _INFRA_MODULES_AVAILABLE:
            return "Infrastructure modules not available. Cannot get analytics."
        
        report = get_usage_report(days=days)
        output = f"**Usage Analytics (Last {days} Days)**\n\n"
        
        most_used = report.get('most_used_tools', [])
        if most_used:
            output += "**Top Tools:**\n"
            for tool in most_used[:5]:
                output += f"- {tool['tool']}: {tool['usage_count']} calls ({tool['success_rate']})\n"
        
        peak_hours = report.get('peak_hours', [])
        if peak_hours:
            output += f"\n**Peak Activity Hours:**\n"
            for hour in peak_hours[:3]:
                output += f"- {hour['hour']}: {hour['usage_count']} interactions\n"
        
        prefs = report.get('user_preferences', {})
        if prefs:
            output += f"\n**Your Profile:**\n"
            output += f"- Favorite Tools: {', '.join(prefs.get('favorite_tools', [])[:3])}\n"
            output += f"- Most Active: {prefs.get('most_active_hour', 'N/A')}\n"
            output += f"- Pattern: {prefs.get('typical_usage_pattern', 'Unknown')}\n"
        
        insights = report.get('insights', [])
        if insights:
            output += f"\n**Insights:**\n"
            output += "\n".join(f"• {insight}" for insight in insights[:3])
        return output
    except Exception as e:
        logging.error(f"Error getting usage analytics: {e}")
        return f"Failed to get usage analytics: {str(e)}"

@function_tool()
async def get_cache_statistics(context: RunContext) -> str: # type: ignore
    """
    Get current cache statistics.
    """
    try:
        if not _INFRA_MODULES_AVAILABLE:
            return "Infrastructure modules not available. Cannot get cache statistics."
        
        stats = get_cache_stats()
        output = "**Cache Statistics**\n\n"
        output += f"- Total Entries: {stats.get('total_entries', 0)} / {stats.get('max_size', 1000)}\n"
        output += f"- Hit Rate: {stats.get('hit_rate', '0%')}\n"
        output += f"- Hits: {stats.get('hits', 0)}\n"
        output += f"- Misses: {stats.get('misses', 0)}\n"
        output += f"- Evictions: {stats.get('evictions', 0)}\n"
        output += f"- Memory Usage: {stats.get('memory_usage_mb', 0):.2f} MB\n"
        return output
    except Exception as e:
        logging.error(f"Error getting cache statistics: {e}")
        return f"Failed to get cache statistics: {str(e)}"


@function_tool()
async def list_mcp_servers(context: RunContext) -> str:  # type: ignore
    """
    List configured Model Context Protocol (MCP) servers, their status, and available external tools.
    """
    try:
        import mcp_client
        st = mcp_client.get_mcp_status()
        servers = st.get("servers", [])
        if not servers:
            return "No MCP servers configured in mcp_servers.json, sir."
        lines = [f"MCP Servers ({st.get('total_tools', 0)} active tools):"]
        for s in servers:
            tools_txt = ", ".join(s.get("tools") or []) or "none"
            err = f" — Error: {s['error']}" if s.get("error") else ""
            lines.append(f"- {s['name']} [{s['status']}] ({s['transport']}): {tools_txt}{err}")
        return "\n".join(lines)
    except Exception as e:
        logging.error(f"Error listing MCP servers: {e}")
        return f"Failed to list MCP servers: {str(e)}"
