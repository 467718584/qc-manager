#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QC数据管理系统 - Flask后端
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from pymongo import MongoClient
import pandas as pd
import csv
import io
import os
from datetime import datetime
import random

app = Flask(__name__)
CORS(app)

# MongoDB连接
try:
    client = MongoClient('localhost', 27017)
    db = client['qc_database']
    qc_collection = db['qc_points']
    files_collection = db['import_files']
    print("[MongoDB] 连接成功")
except:
    print("[MongoDB] 连接失败，使用模拟数据")
    client = None
    db = None
    qc_collection = None
    files_collection = None


# 模拟数据
MOCK_POINTS = [
    {'_id': i, 'point_id': f'QC{str(i).zfill(4)}', 'x_coord': 116.3 + random.random() * 0.1, 
     'y_coord': 39.9 + random.random() * 0.1, 'z_coord': random.random() * 100,
     'point_name': f'检测点{i}', 'point_type': random.choice(['A', 'B', 'C']),
     'quality_status': random.choice(['合格', '待检', '不合格']),
     'created_at': datetime.now().isoformat()}
    for i in range(1, 51)
]


def get_collection():
    """获取集合"""
    if qc_collection is None:
        return None
    return qc_collection


# ==================== API接口 ====================

@app.route('/')
def index():
    return {'message': 'QC数据管理系统API', 'version': '1.0.0'}


@app.route('/api/qc/list', methods=['GET'])
def get_qc_list():
    """获取QC点列表"""
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('page_size', 20))
    
    collection = get_collection()
    
    if collection is None:
        # 使用模拟数据
        start = (page - 1) * page_size
        end = start + page_size
        points = MOCK_POINTS[start:end]
        total = len(MOCK_POINTS)
    else:
        total = collection.count_documents({})
        points = list(collection.find().skip(start).limit(page_size))
        for p in points:
            p['_id'] = str(p['_id'])
    
    return {
        'success': True,
        'data': {
            'list': points,
            'total': total,
            'page': page,
            'page_size': page_size
        }
    }


@app.route('/api/qc/<point_id>', methods=['GET'])
def get_qc_detail(point_id):
    """获取QC点详情"""
    collection = get_collection()
    
    if collection is None:
        point = next((p for p in MOCK_POINTS if p['point_id'] == point_id), None)
    else:
        point = collection.find_one({'point_id': point_id})
        if point:
            point['_id'] = str(point['_id'])
    
    if point:
        return {'success': True, 'data': point}
    return {'success': False, 'message': '点位不存在'}


@app.route('/api/qc/import', methods=['POST'])
def import_qc_file():
    """导入SPS文件"""
    if 'file' not in request.files:
        return {'success': False, 'message': '请上传文件'}
    
    file = request.files['file']
    filename = file.filename
    
    # 解析文件
    content = file.read().decode('utf-8')
    lines = content.strip().split('\n')
    
    points = []
    for line in lines:
        if line.strip():
            parts = line.split(',')
            if len(parts) >= 3:
                points.append({
                    'point_id': parts[0].strip(),
                    'x_coord': float(parts[1].strip()) if parts[1].strip().replace('.', '').replace('-', '').isdigit() else 0,
                    'y_coord': float(parts[2].strip()) if len(parts) > 2 and parts[2].strip().replace('.', '').replace('-', '').isdigit() else 0,
                    'z_coord': float(parts[3].strip()) if len(parts) > 3 and parts[3].strip().replace('.', '').replace('-', '').isdigit() else 0,
                    'point_name': parts[0].strip(),
                    'point_type': 'A',
                    'quality_status': '待检',
                    'created_at': datetime.now().isoformat()
                })
    
    # 保存到数据库
    collection = get_collection()
    if collection:
        if points:
            collection.insert_many(points)
    
    # 记录导入文件
    file_record = {
        'filename': filename,
        'file_type': 'SPS',
        'record_count': len(points),
        'import_user': 'admin',
        'imported_at': datetime.now().isoformat()
    }
    
    if files_collection and collection:
        files_collection.insert_one(file_record)
    
    return {
        'success': True,
        'data': {
            'filename': filename,
            'count': len(points)
        }
    }


@app.route('/api/qc/export', methods=['GET'])
def export_qc_csv():
    """导出QC数据为CSV"""
    qc_type = request.args.get('type', 'all')
    
    collection = get_collection()
    
    if collection is None:
        points = MOCK_POINTS
    else:
        if qc_type == 'qualified':
            points = list(collection.find({'quality_status': '合格'}))
        elif qc_type == 'unqualified':
            points = list(collection.find({'quality_status': '不合格'}))
        else:
            points = list(collection.find())
    
    # 生成CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    # 表头
    writer.writerow(['点位ID', 'X坐标', 'Y坐标', 'Z坐标', '点位名称', '点位类型', '质量状态', '创建时间'])
    
    # 数据
    for p in points:
        writer.writerow([
            p.get('point_id', ''),
            p.get('x_coord', 0),
            p.get('y_coord', 0),
            p.get('z_coord', 0),
            p.get('point_name', ''),
            p.get('point_type', ''),
            p.get('quality_status', ''),
            p.get('created_at', '')
        ])
    
    output.seek(0)
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'qc_export_{datetime.now().strftime("%Y%m%d")}.csv'
    )


@app.route('/api/qc/stats', methods=['GET'])
def get_qc_stats():
    """获取QC统计信息"""
    collection = get_collection()
    
    if collection is None:
        total = len(MOCK_POINTS)
        qualified = len([p for p in MOCK_POINTS if p['quality_status'] == '合格'])
        unqualified = len([p for p in MOCK_POINTS if p['quality_status'] == '不合格'])
        pending = len([p for p in MOCK_POINTS if p['quality_status'] == '待检'])
    else:
        total = collection.count_documents({})
        qualified = collection.count_documents({'quality_status': '合格'})
        unqualified = collection.count_documents({'quality_status': '不合格'})
        pending = collection.count_documents({'quality_status': '待检'})
    
    # 按类型统计
    type_stats = {}
    if collection:
        for t in ['A', 'B', 'C']:
            type_stats[t] = collection.count_documents({'point_type': t})
    else:
        for t in ['A', 'B', 'C']:
            type_stats[t] = len([p for p in MOCK_POINTS if p['point_type'] == t])
    
    return {
        'success': True,
        'data': {
            'total': total,
            'qualified': qualified,
            'unqualified': unqualified,
            'pending': pending,
            'qualified_rate': round(qualified / total * 100, 2) if total > 0 else 0,
            'type_stats': type_stats
        }
    }


@app.route('/api/map/points', methods=['GET'])
def get_map_points():
    """获取地图点位"""
    collection = get_collection()
    
    if collection is None:
        points = MOCK_POINTS
    else:
        points = list(collection.find())
    
    # 转换为地图格式
    map_points = []
    for p in points:
        map_points.append({
            'id': p.get('point_id'),
            'name': p.get('point_name'),
            'position': [p.get('x_coord', 0), p.get('y_coord', 0)],
            'type': p.get('point_type'),
            'status': p.get('quality_status')
        })
    
    return {'success': True, 'data': map_points}


@app.route('/api/files', methods=['GET'])
def get_file_records():
    """获取文件导入记录"""
    collection = files_collection
    
    if collection is None:
        files = [
            {'_id': 1, 'filename': 'sample1.sps', 'file_type': 'SPS', 'record_count': 50, 'import_user': 'admin', 'imported_at': '2026-03-09T10:00:00'},
            {'_id': 2, 'filename': 'sample2.sps', 'file_type': 'SPS', 'record_count': 30, 'import_user': 'admin', 'imported_at': '2026-03-08T15:30:00'},
        ]
    else:
        files = list(collection.find().sort('imported_at', -1).limit(10))
        for f in files:
            f['_id'] = str(f['_id'])
    
    return {'success': True, 'data': files}


# 启动服务
if __name__ == '__main__':
    print("=" * 50)
    print("QC数据管理系统 API服务启动")
    print("访问 http://localhost:5000")
    print("=" * 50)
    app.run(host='0.0.0.0', port=5000, debug=True)
