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
                elif filter_tag == 'goldman_sachs':
                    # Check in custom_fields for Goldman Sachs
                    mask = df['custom_fields'].apply(
                        lambda x: self._check_goldman_sachs(x) if isinstance(x, dict) else False
                    )
                    df = df[mask]
            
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
    
    def _check_goldman_sachs(self, custom_fields):
        """Check if item is from Goldman Sachs"""
        if not custom_fields:
            return False
        
        # Check sender tag
        sender = custom_fields.get('sender', {})
        if sender and sender.get('tag', '').lower() == 'goldman sachs':
            return True
        
        # Check tags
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
    
    def _get_filter_tags(self, row, custom_fields):
        """Get filter tags for an item"""
        tags = []
        
        # Add source type as tag
        source_type = row.get('source_type', '')
        if source_type:
            tags.append(source_type)
        
        # Check for Goldman Sachs
        if self._check_goldman_sachs(custom_fields):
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
                'is_goldman': self._check_goldman_sachs(custom_fields),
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

@app.route('/api/sender-stats')
def sender_stats():
    """Get sender statistics"""
    try:
        # Get all data
        df = sage4.table.to_pandas()
        
        # Count by sender (from custom_fields)
        sender_counts = {}
        for _, row in df.iterrows():
            custom_fields = row.get('custom_fields', {})
            if isinstance(custom_fields, dict):
                sender = custom_fields.get('sender', {})
                if sender and isinstance(sender, dict):
                    sender_tag = sender.get('tag', '')
                    if sender_tag:
                        sender_counts[sender_tag] = sender_counts.get(sender_tag, 0) + 1
        
        return jsonify(sender_counts)
    except Exception as e:
        logger.error(f"Error getting sender stats: {e}")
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
