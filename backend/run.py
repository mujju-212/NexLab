import os

# Monkey-patch stdlib I/O BEFORE importing Flask/httpx/SQLAlchemy when running
# under eventlet (e.g. `gunicorn -k eventlet run:app`), so outbound LLM HTTP
# calls yield cooperatively instead of stalling the entire worker.
if os.environ.get('SOCKETIO_ASYNC_MODE', '').strip().lower() == 'eventlet':
    try:
        import eventlet
        eventlet.monkey_patch()
        try:
            from psycogreen.eventlet import patch_psycopg
            patch_psycopg()
        except ImportError:
            pass
    except ImportError:
        pass

from app import create_app, socketio

app = create_app()

if __name__ == '__main__':
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', '0') == '1'
    is_prod = os.environ.get('FLASK_ENV', 'development').lower() == 'production'

    # socketio.run() is required for WebSocket support.
    # For production, set SOCKETIO_ASYNC_MODE=eventlet in your env and run:
    #   gunicorn -k eventlet -w 1 run:app
    print(f'[socketio] serving on http://{host}:{port} (debug={debug})')
    run_kwargs = dict(host=host, port=port, debug=debug)
    if not is_prod:
        run_kwargs['allow_unsafe_werkzeug'] = True
    socketio.run(app, **run_kwargs)
