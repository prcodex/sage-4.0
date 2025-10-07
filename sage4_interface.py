#!/usr/bin/env python3
"""
SAGE 4.0 - Single Database Interface (FIXED)
Flask application serving the unified feed from single LanceDB with custom_fields
"""

import os
import json
import logging
from datetime import datetime, timedelta
from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
import lancedb
import pandas as pd
import numpy as np
import re

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)
app.config['JSON_SORT_KEYS'] = False

class SAGE4Interface:
    """SAGE 4.0 Interface - Single LanceDB with infinite flexibility"""
    
    # Define sender detection rules (domain -> sender tag)
    SENDER_RULES = {
        '@gs.com': 'Goldman Sachs',
        '@goldmansachs.com': 'Goldman Sachs',
        '@itau.com.br': 'Itau',
        '@itau.com': 'Itau',
        '@itaubba.com.br': 'Itau',
        '@bloomberg.com': 'Bloomberg',
        '@bloomberg.net': 'Bloomberg',
        '@ft.com': 'Financial Times',
        '@wsj.com': 'Wall Street Journal',
        '@dowjones.com': 'Wall Street Journal',
        '@jpmorgan.com': 'J.P. Morgan',
        '@jpmchase.com': 'J.P. Morgan',
        '@rosenbergresearch.com': 'Rosenberg Research',
        '@substack.com': 'Substack Newsletters',
        '@morganstanley.com': 'Morgan Stanley',
        '@citi.com': 'Citigroup',
        '@citigroup.com': 'Citigroup',
        '@bankofamerica.com': 'Bank of America',
        '@barclays.com': 'Barclays',
        '@db.com': 'Deutsche Bank',
        '@deutschebank.com': 'Deutsche Bank'
    }
    
    def __init__(self):
        """Initialize SAGE 4.0 connection"""
        try:
            # Connect to SAGE 4.0 database
            self.db = lancedb.connect("s3://sage-unified-feed-lance/sage4/")
            self.table = self.db.open_table("unified_feed")
            logger.info("✅ Connected to SAGE 4.0 single database")
        except Exception as e:
            logger.error(f"Failed to connect to SAGE 4.0: {e}")
            raise
    
    def get_feed(self, filter_tag=None, limit=100, offset=0):
        """Get feed items with filtering"""
        try:
            # Get all data
            df = self.table.to_pandas()
            
            # Filter by tag if specified
            if filter_tag and filter_tag != 'all':
                if filter_tag == 'email':
                    df = df[df['source_type'] == 'email']
                elif filter_tag == 'twitter':
                    df = df[df['source_type'] == 'twitter']
                elif filter_tag == 'newsfeed':
                    # Filter by Feed_Type_Flag = 'newsfeed'
                    mask = df.apply(
                        lambda row: row.get('custom_fields', {}).get('Feed_Type_Flag') == 'newsfeed' 
                        if isinstance(row.get('custom_fields'), dict) else False,
                        axis=1
                    )
                    df = df[mask]
                    logger.info(f"Found {mask.sum()} items with Feed_Type_Flag='newsfeed'")
                elif filter_tag == 'goldman_sachs':
                    # Check for Goldman Sachs with enhanced email detection
                    mask = df.apply(
                        lambda row: self._check_goldman_sachs(
                            row.get('custom_fields', {}) if isinstance(row.get('custom_fields'), dict) else {},
                            row
                        ),
                        axis=1
                    )
                    df = df[mask]
                elif filter_tag.startswith('sender:'):
                    # Handle sender-specific filters
                    sender_name = filter_tag.replace('sender:', '').strip()
                    logger.info(f"Filtering by sender: {sender_name}")
                    
                    # First check stored SenderTag, then fall back to dynamic detection
                    def check_sender(row):
                        # Check stored SenderTag first (faster)
                        custom_fields = row.get('custom_fields', {})
                        if isinstance(custom_fields, dict):
                            if custom_fields.get('SenderTag') == sender_name:
                                return True
                        
                        # Fall back to dynamic detection
                        return self.detect_sender_from_email(row) == sender_name
                    
                    mask = df.apply(check_sender, axis=1)
                    df = df[mask]
                    logger.info(f"Found {mask.sum()} items for sender: {sender_name} (using stored tags + dynamic detection)")
            
            # Sort by created_at
            df['created_at'] = pd.to_datetime(df['created_at'], errors='coerce')
            df = df.sort_values('created_at', ascending=False, na_position='last')
            
            # Apply pagination
            total_count = len(df)
            df_page = df.iloc[offset:offset + limit]
            
            # Convert to records
            items = []
            for _, row in df_page.iterrows():
                item = self._format_item(row)
                items.append(item)
            
            return {
                'items': items,
                'total': total_count,
                'has_more': (offset + limit) < total_count
            }
            
        except Exception as e:
            logger.error(f"Error getting feed: {e}")
            import traceback
            traceback.print_exc()
            return {'items': [], 'total': 0, 'has_more': False}
    
    def _check_goldman_sachs(self, custom_fields, row_data=None):
        """Check if item is from Goldman Sachs - Enhanced with email domain detection"""
        # Method 1: Check email domain for @gs.com
        if row_data is not None:
            # Check author_email field
            author_email = row_data.get('author_email', '')
            if author_email and '@gs.com' in str(author_email).lower():
                logger.info(f"Detected Goldman Sachs by email: {author_email}")
                return True
            
            # Check author field for email patterns
            author = row_data.get('author', '')
            if author and '@gs.com' in str(author).lower():
                logger.info(f"Detected Goldman Sachs in author field: {author}")
                return True
            
            # Check content_text for From: lines with @gs.com
            content = row_data.get('content_text', '')
            if content:
                import re
                # Look for email patterns in content
                from_pattern = r'From:.*@gs\.com'
                sender_pattern = r'Sender:.*@gs\.com'
                reply_to_pattern = r'Reply-To:.*@gs\.com'
                
                if (re.search(from_pattern, content, re.IGNORECASE) or 
                    re.search(sender_pattern, content, re.IGNORECASE) or
                    re.search(reply_to_pattern, content, re.IGNORECASE)):
                    logger.info("Detected Goldman Sachs by email header in content")
                    return True
        
        if not custom_fields:
            return False
        
        # Method 2: Check sender in custom_fields
        sender = custom_fields.get('sender', {})
        if sender:
            # Check sender email
            sender_email = sender.get('email', '')
            if sender_email and '@gs.com' in str(sender_email).lower():
                logger.info(f"Detected Goldman Sachs by sender email in custom_fields: {sender_email}")
                return True
            # Check sender tag
            if sender.get('tag', '').lower() == 'goldman sachs':
                return True
        
        # Method 3: Check tags (existing)
        tags = custom_fields.get('tags', {})
        if tags:
            custom_tags = tags.get('custom_tags', [])
            if isinstance(custom_tags, list):
                for tag in custom_tags:
                    if 'goldman' in str(tag).lower():
                        return True
        
        return False
    
    def _format_item(self, row):
        """Format item for API response"""
        try:
            # Get custom fields safely
            custom_fields = row.get('custom_fields', {})
            if not isinstance(custom_fields, dict):
                custom_fields = {}
            
            # Format created_at
            created_at = row.get('created_at')
            if pd.notna(created_at):
                if hasattr(created_at, 'isoformat'):
                    created_at_str = created_at.isoformat()
                else:
                    created_at_str = str(created_at)
            else:
                created_at_str = datetime.now().isoformat()
            
            # Build response
            item = {
                'id': str(row.get('id', '')),
                'source_type': row.get('source_type', 'unknown'),
                'created_at': created_at_str,
                'author': row.get('author', ''),
                'title': row.get('title', row.get('subject', '')),
                'content_html': row.get('content_html', ''),
                'content_text': row.get('content_text', '')[:500] if row.get('content_text') else '',
                
                # Add filter tags for compatibility with SAGE 3.0 interface
                'filter_tags': self._get_filter_tags(row, custom_fields)
            }
            
            return item
            
        except Exception as e:
            logger.error(f"Error formatting item: {e}")
            return {
                'id': 'error',
                'source_type': 'error',
                'created_at': datetime.now().isoformat(),
                'author': 'Error',
                'title': 'Error loading item',
                'content_html': '',
                'content_text': str(e),
                'filter_tags': []
            }
    
    def determine_feed_type_flag(self, row_data):
        """Determine Feed_Type_Flag for an item"""
        # Check source_type first
        source_type = row_data.get('source_type', '')
        if source_type == 'twitter':
            return 'newsfeed'
        
        # Check SenderTag - ONLY Bloomberg Feed (alerts), NOT Bloomberg News (editorial)
        custom_fields = row_data.get('custom_fields', {})
        if isinstance(custom_fields, dict):
            sender_tag = custom_fields.get('SenderTag', '')
            if sender_tag == 'Bloomberg Feed':  # Alerts/feeds only
                return 'newsfeed'
        
        # Everything else is "other" (including Bloomberg News)
        return 'other'
    
    def detect_sender_from_email(self, row_data):
        """Detect sender organization from email patterns"""
        # Check author field for specific patterns first
        author = str(row_data.get('author', '')).lower()
        title = str(row_data.get('title', '')).lower()
        
        # PRIORITY 1: Check Itau BEFORE Bloomberg (to prevent mis-tagging)
        if 'itau' in author or 'itaú' in author or 'itaù' in author:
            logger.info(f"Detected Itau from author: {row_data.get('author')}")
            return 'Itau'
        if 'itau' in title or 'itaú' in title or 'ita ' in title:
            logger.info(f"Detected Itau from title: {row_data.get('title')}")
            return 'Itau'
        
        # PRIORITY 2: Check Substack (independent media)
        if 'substack' in author:
            logger.info(f"Detected Substack from author: {row_data.get('author')}")
            return 'Substack Newsletters'
        if 'substack' in title:
            logger.info(f"Detected Substack from title: {row_data.get('title')}")
            return 'Substack Newsletters'
        # Check content for substack.com
        content_text = str(row_data.get('content_text', '') or '')[:2000].lower()
        content_html = str(row_data.get('content_html', '') or '')[:2000].lower()
        if 'substack.com' in content_text or 'substack.com' in content_html:
            logger.info(f"Detected Substack from content")
            return 'Substack Newsletters'
        
        # PRIORITY 3: Other direct author pattern matching
        if 'gs macro' in author or 'goldman sachs' in author or 'gs research' in author:
            logger.info(f"Detected Goldman Sachs from author: {row_data.get('author')}")
            return 'Goldman Sachs'
        if 'bloomberg' in author:
            return 'Bloomberg'
        if 'wsj' in author or 'wall street journal' in author:
            return 'Wall Street Journal'
        if 'rosenberg' in author:
            return 'Rosenberg Research'
        if 'ft.com' in author or 'financial times' in author:
            return 'Financial Times'
        if 'jpmorgan' in author or 'j.p. morgan' in author or 'jp morgan' in author:
            return 'J.P. Morgan'
        
        # Check various fields for email addresses
        fields_to_check = ['author_email', 'author', 'content_text']
        
        for field in fields_to_check:
            value = row_data.get(field, '')
            if value:
                value_str = str(value).lower()
                # Check each sender rule
                for domain, sender_tag in self.SENDER_RULES.items():
                    if domain in value_str:
                        logger.info(f"Detected {sender_tag} from {domain} in {field}")
                        return sender_tag
        
        # Check custom_fields
        custom_fields = row_data.get('custom_fields', {})
        if isinstance(custom_fields, dict):
            sender = custom_fields.get('sender', {})
            if sender and isinstance(sender, dict):
                sender_email = sender.get('email', '')
                if sender_email:
                    email_lower = str(sender_email).lower()
                    for domain, sender_tag in self.SENDER_RULES.items():
                        if domain in email_lower:
                            logger.info(f"Detected {sender_tag} from {domain} in custom_fields")
                            return sender_tag
        
        return None
    
    def _get_filter_tags(self, row, custom_fields):
        """Get filter tags for an item"""
        tags = []
        
        # Add source type as tag
        source_type = row.get('source_type', '')
        if source_type:
            tags.append(source_type)
        
        # Check for Goldman Sachs with full row data
        if self._check_goldman_sachs(custom_fields, row):
            tags.append('goldman_sachs')
        
        return tags
    
    def get_email(self, email_id):
        """Get a single email by ID"""
        try:
            # Get all data
            df = self.table.to_pandas()
            
            # Find the email by ID
            mask = df['id'] == email_id
            if not mask.any():
                return None
            
            row = df[mask].iloc[0]
            
            # Get custom fields
            custom_fields = row.get('custom_fields', {})
            if not isinstance(custom_fields, dict):
                custom_fields = {}
            
            # Format created_at
            created_at = row.get('created_at')
            if pd.notna(created_at):
                if hasattr(created_at, 'isoformat'):
                    created_at_str = created_at.isoformat()
                else:
                    created_at_str = str(created_at)
            else:
                created_at_str = datetime.now().isoformat()
            
            # Build full email response
            email_data = {
                'id': str(row.get('id', '')),
                'source_type': row.get('source_type', 'email'),
                'created_at': created_at_str,
                'author': row.get('author', ''),
                'author_email': row.get('author_email', custom_fields.get('sender', {}).get('email', '')),
                'title': row.get('title', row.get('subject', '')),
                'subject': row.get('title', row.get('subject', '')),
                'content_html': row.get('content_html', ''),
                'content_text': row.get('content_text', ''),
                'is_goldman': self._check_goldman_sachs(custom_fields, row),
                'filter_tags': self._get_filter_tags(row, custom_fields)
            }
            
            return email_data
            
        except Exception as e:
            logger.error(f"Error getting email {email_id}: {e}")
            import traceback
            traceback.print_exc()
            return None

# Initialize SAGE 4.0 interface
sage4 = SAGE4Interface()

@app.route('/')
def index():
    """Main interface"""
    return render_template('sage_4.0_interface.html')

@app.route('/api/feed')
def api_feed():
    """Get feed items - Compatible with SAGE 3.0 interface"""
    # Accept both 'filter' and 'type' for compatibility
    filter_tag = request.args.get('type') or request.args.get('filter', 'all')
    limit = int(request.args.get('limit', 100))
    offset = int(request.args.get('offset', 0))
    
    result = sage4.get_feed(
        filter_tag=filter_tag,
        limit=limit,
        offset=offset
    )
    
    return jsonify(result)

@app.route('/api/feed-type-stats')
def feed_type_stats():
    """Get Feed_Type_Flag statistics"""
    try:
        # Get all data
        df = sage4.table.to_pandas()
        
        # Count by Feed_Type_Flag
        type_counts = {'newsfeed': 0, 'other': 0}
        
        for _, row in df.iterrows():
            custom_fields = row.get('custom_fields', {})
            if isinstance(custom_fields, dict):
                feed_type = custom_fields.get('Feed_Type_Flag', 'other')
                type_counts[feed_type] = type_counts.get(feed_type, 0) + 1
        
        return jsonify(type_counts)
        
    except Exception as e:
        logger.error(f"Error getting feed type stats: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/sender-stats')
def sender_stats():
    """Get sender statistics with enhanced email detection"""
    try:
        # Get all data
        df = sage4.table.to_pandas()
        
        # Count by sender using enhanced detection
        sender_counts = {}
        detected_senders = []
        
        for _, row in df.iterrows():
            # First check stored SenderTag (priority)
            custom_fields = row.get('custom_fields', {})
            sender_tag = None
            
            if isinstance(custom_fields, dict):
                sender_tag = custom_fields.get('SenderTag')
            
            if sender_tag:
                # Use stored SenderTag
                sender_counts[sender_tag] = sender_counts.get(sender_tag, 0) + 1
                if sender_tag not in detected_senders:
                    detected_senders.append(sender_tag)
            else:
                # Fall back to dynamic detection for untagged items
                detected_sender = sage4.detect_sender_from_email(row)
                
                if detected_sender:
                    sender_counts[detected_sender] = sender_counts.get(detected_sender, 0) + 1
                    if detected_sender not in detected_senders:
                        detected_senders.append(detected_sender)
        
        # Log detection results
        if detected_senders:
            logger.info(f"Detected senders by email domain: {detected_senders}")
        
        return jsonify(sender_counts)
    except Exception as e:
        logger.error(f"Error getting sender stats: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({})

@app.route('/api/email/<email_id>')
def api_email(email_id):
    """Get single email details"""
    try:
        # Decode the email ID (it might be URL encoded)
        from urllib.parse import unquote
        email_id = unquote(email_id)
        
        email_data = sage4.get_email(email_id)
        if email_data:
            return jsonify(email_data)
        else:
            return jsonify({'error': 'Email not found'}), 404
    except Exception as e:
        logger.error(f"Error in api_email: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/health')
def health():
    """Health check endpoint"""
    try:
        df = sage4.table.to_pandas()
        return jsonify({
            'status': 'healthy',
            'version': '4.0',
            'architecture': 'single_database',
            'total_items': len(df),
            'custom_fields': 'enabled',
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8540))
    logger.info(f"Starting SAGE 4.0 on port {port}")
    logger.info("Single database architecture with infinite flexibility via custom_fields")
    app.run(host='0.0.0.0', port=port, debug=False)  # debug=False for stability
