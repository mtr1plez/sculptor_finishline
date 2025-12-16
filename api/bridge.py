# -*- coding: utf-8 -*-
"""
Python-Electron Bridge
HTTP server that handles requests from Electron main process
"""
import sys
import os
import re 
from pathlib import Path

# Add src directory to path - get absolute path from api/ to src/
current_dir = Path(__file__).parent  # api/
project_root = current_dir.parent    # Sculptor/
src_dir = project_root / 'src'

# Add to Python path
sys.path.insert(0, str(src_dir))
sys.path.insert(0, str(project_root))

print(f"📁 Project root: {project_root}")
print(f"📁 Source directory: {src_dir}")
print(f"🐍 Python path: {sys.path[:3]}")

import json
from flask import Flask, request, jsonify
from flask_cors import CORS
import threading

# Import modules from src/
try:
    from pipeline import SculptorPipeline
    from project_manager import ProjectManager
    print("✅ Successfully imported SculptorPipeline and ProjectManager")
except ImportError as e:
    print(f"❌ Import error: {e}")
    print(f"Current working directory: {os.getcwd()}")
    print(f"Files in src/: {list(src_dir.glob('*.py'))}")
    raise

app = Flask(__name__)
CORS(app)

# Allow large file uploads (10GB max)
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024 * 1024  # 10GB

# Global instances - use correct root path
pipeline = None
project_manager = ProjectManager(projects_root=str(project_root / 'data' / 'projects'))

@app.route('/', methods=['GET'])
def index():
    """Root endpoint - API info"""
    return jsonify({
        'name': 'Sculptor Pro API',
        'version': '1.0.0',
        'status': 'running',
        'endpoints': {
            'health': '/health',
            'projects': '/projects',
            'pipeline': '/pipeline/run',
            'step': '/pipeline/step',
            'export': '/export'
        }
    })

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'ok'})

@app.route('/projects', methods=['GET'])
def get_projects():
    """Get list of all projects"""
    try:
        projects = project_manager.list_projects()
        return jsonify({
            'success': True,
            'projects': projects
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/projects', methods=['POST'])
def create_project():
    """Create a new project"""
    try:
        data = request.json
        project_name = data.get('name')
        movie_path = data.get('moviePath')
        voice_path = data.get('voicePath')
        
        if not all([project_name, movie_path, voice_path]):
            return jsonify({
                'success': False,
                'error': 'Missing required fields'
            }), 400
        
        # Create project directory structure
        project_path = project_manager.create_project(project_name)
        
        # Copy files to input directory
        import shutil
        input_dir = project_path / 'input'
        
        shutil.copy(movie_path, input_dir / 'movie.mp4')
        shutil.copy(voice_path, input_dir / 'voice.mp3')
        
        # Update config
        project_manager.update_config(project_name)
        
        return jsonify({
            'success': True,
            'project': {
                'name': project_name,
                'path': str(project_path)
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/projects/upload', methods=['POST'])
def create_project_upload():
    """Create project with file upload (for browser mode)"""
    try:
        from werkzeug.utils import secure_filename
        
        project_name = request.form.get('name')
        movie_file = request.files.get('movie')
        voice_file = request.files.get('voice')
        
        if not all([project_name, movie_file, voice_file]):
            return jsonify({
                'success': False,
                'error': 'Missing required fields'
            }), 400
        
        # Create project directory structure
        project_path = project_manager.create_project(project_name)
        input_dir = project_path / 'input'
        
        # Save uploaded files
        movie_file.save(input_dir / 'movie.mp4')
        voice_file.save(input_dir / 'voice.mp3')
        
        # Update config
        project_manager.update_config(project_name)
        
        return jsonify({
            'success': True,
            'project': {
                'name': project_name,
                'path': str(project_path)
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/projects/<project_name>', methods=['DELETE'])
def delete_project(project_name):
    """Delete a project"""
    try:
        import shutil
        project_path = project_manager.projects_root / project_name
        
        if project_path.exists():
            shutil.rmtree(project_path)
        
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/projects/<project_name>/status', methods=['GET'])
def get_project_status(project_name):
    """Get project processing status"""
    try:
        info = project_manager.get_project_info(project_name)
        return jsonify({
            'success': True,
            'status': info
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/pipeline/run', methods=['POST'])
def run_pipeline():
    """Run the full pipeline"""
    try:
        data = request.json
        project_name = data.get('project')
        force = data.get('force', False)
        
        # Update config to use this project
        project_manager.update_config(project_name)
        
        # Run pipeline in background thread
        global pipeline
        pipeline = SculptorPipeline()
        
        def run():
            pipeline.run(force=force)
        
        thread = threading.Thread(target=run)
        thread.start()
        
        return jsonify({
            'success': True,
            'message': 'Pipeline started'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/pipeline/step', methods=['POST'])
def run_step():
    """Run a single pipeline step"""
    try:
        data = request.json
        step_name = data.get('step')
        project_name = data.get('project')
        movie_title = data.get('movieTitle')  # For frame analysis
        
        # Update config
        project_manager.update_config(project_name)
        
        # Map step names to functions
        step_map = {
            'audio': 'audio_transcriber',
            'video': 'video_indexer',
            'scene': 'frame_analyzer',
            'matcher': 'smart_matcher'
        }
        
        if step_name not in step_map:
            return jsonify({
                'success': False,
                'error': f'Unknown step: {step_name}'
            }), 400
        
        # Check if movie title is required
        if step_name == 'scene' and not movie_title:
            return jsonify({
                'success': False,
                'error': 'Movie title is required for scene analysis',
                'requires_input': True,
                'input_type': 'movie_title'
            }), 400
        
        # Run in background
        def run():
            if step_name == 'audio':
                from audio_transcriber import transcribe_audio
                from transcript_optimizer import optimize_transcript
                transcribe_audio()
                optimize_transcript()
            elif step_name == 'video':
                from video_indexer import run_indexer
                run_indexer()
            elif step_name == 'scene':
                from frame_analyzer import analyze_frames
                from frame_expander import expand_frame_analysis
                analyze_frames(movie_title=movie_title)
                expand_frame_analysis()
            elif step_name == 'matcher':
                from smart_matcher import create_edit_plan
                create_edit_plan()
        
        thread = threading.Thread(target=run)
        thread.start()
        
        return jsonify({
            'success': True,
            'step': step_name
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/export', methods=['POST'])
def export_xml():
    """Export to Premiere Pro XML"""
    try:
        data = request.json
        project_name = data.get('project')
        
        # Update config
        project_manager.update_config(project_name)
        
        # Run export
        global pipeline
        if pipeline is None:
            pipeline = SculptorPipeline()
        
        success = pipeline.export_xml()
        
        return jsonify({
            'success': success
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/projects/<project_name>/edit-plan', methods=['GET'])
def get_edit_plan(project_name):
    """Get edit plan for preview"""
    try:
        project_path = project_manager.projects_root / project_name
        edit_plan_file = project_path / 'cache' / 'edit_plan.json'
        
        if not edit_plan_file.exists():
            return jsonify({
                'success': False,
                'error': 'Edit plan not found'
            }), 404
        
        with open(edit_plan_file, 'r', encoding='utf-8') as f:
            plan = json.load(f)
        
        return jsonify({
            'success': True,
            'plan': plan
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/projects/<project_name>/voice.mp3', methods=['GET'])
def get_voice(project_name):
    """Get voice audio file"""
    try:
        project_path = project_manager.projects_root / project_name
        voice_path = project_path / 'input' / 'voice.mp3'
        
        if not voice_path.exists():
            return "Voice file not found", 404
        
        from flask import send_file
        return send_file(str(voice_path), mimetype='audio/mpeg')
        
    except Exception as e:
        return str(e), 500
    
@app.route('/projects/<project_name>/movie.mp4', methods=['GET'])
def get_movie(project_name):
    """Get movie video file with support for range requests (streaming)"""
    try:
        project_path = project_manager.projects_root / project_name
        movie_path = project_path / 'input' / 'movie.mp4'
        
        if not movie_path.exists():
            return "Movie file not found", 404
        
        from flask import send_file, request, Response
        import os
        
        # Support for HTTP Range requests (важно для видео!)
        range_header = request.headers.get('Range', None)
        
        if not range_header:
            # Обычная отправка
            return send_file(str(movie_path), mimetype='video/mp4')
        
        # Обработка Range request для streaming
        size = os.path.getsize(movie_path)
        byte1, byte2 = 0, None
        
        m = re.search(r'(\d+)-(\d*)', range_header)
        g = m.groups()
        
        if g[0]:
            byte1 = int(g[0])
        if g[1]:
            byte2 = int(g[1])
        
        length = size - byte1
        if byte2 is not None:
            length = byte2 + 1 - byte1
        
        data = None
        with open(movie_path, 'rb') as f:
            f.seek(byte1)
            data = f.read(length)
        
        rv = Response(data, 206, mimetype='video/mp4', direct_passthrough=True)
        rv.headers.add('Content-Range', f'bytes {byte1}-{byte1 + length - 1}/{size}')
        rv.headers.add('Accept-Ranges', 'bytes')
        return rv
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return str(e), 500


@app.route('/projects/<project_name>/scene-index', methods=['GET'])
def get_scene_index(project_name):
    """Get scene index for accurate video timecodes"""
    try:
        project_path = project_manager.projects_root / project_name
        scene_index_file = project_path / 'cache' / 'scene_index.json'
        
        if not scene_index_file.exists():
            return jsonify({
                'success': False,
                'error': 'Scene index not found'
            }), 404
        
        with open(scene_index_file, 'r', encoding='utf-8') as f:
            scenes = json.load(f)
        
        return jsonify({
            'success': True,
            'scenes': scenes
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/pipeline/fix-timings', methods=['POST'])
def fix_scene_timings():
    """Automatically fix scene timings after video indexing"""
    try:
        data = request.json
        project_name = data.get('project')
        offset = data.get('offset')  # None = use default 0.2
        
        # Update config to use this project
        project_manager.update_config(project_name)
        
        # Import and run fixer
        from scene_timing_fixer import fix_timings_for_project
        
        stats = fix_timings_for_project(project_name, offset)
        
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

if __name__ == '__main__':
    print('🚀 Python Bridge starting...')
    print(f'📍 API will be available at: http://localhost:5000')
    print(f'📍 Health check: http://localhost:5000/health')
    print(f'📍 API info: http://localhost:5000/')
    print('\n🔧 Starting Flask server...\n')
    
    try:
        app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)
    except Exception as e:
        print(f'\n❌ Failed to start server: {e}')
        import traceback
        traceback.print_exc()