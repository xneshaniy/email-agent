"""
Tracking Module: Handles pixel and link tracking generation.
Supports custom tracking domains.
"""

import urllib.parse
import re
import os

def generate_tracking_pixel(campaign_id: str, base_url: str) -> str:
    """Generates the HTML for a tracking pixel."""
    pixel_url = f"{base_url}/t/{campaign_id}.png"
    return f'<img src="{pixel_url}" width="1" height="1" style="display:none !important;" />'

def wrap_links_with_tracking(html_body: str, campaign_id: str, base_url: str) -> str:
    """Wraps all <a> links in the HTML body with a redirect link for tracking."""
    
    def replace_link(match):
        original_url = match.group(2)
        # Skip internal tracking or empty URLs
        if "/l/" in original_url or not original_url:
            return match.group(0)
            
        encoded_url = urllib.parse.quote(original_url)
        tracking_url = f"{base_url}/l/{campaign_id}?url={encoded_url}"
        return f'{match.group(1)}href="{tracking_url}"'

    # Regex to find href attributes in <a> tags
    link_pattern = re.compile(r'(<a\s+[^>]*?)href="([^"]+)"', re.IGNORECASE)
    return link_pattern.sub(replace_link, html_body)
