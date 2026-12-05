import sys
try:
    import google.genai
    print("google.genai available:", google.genai.__version__ if hasattr(google.genai, '__version__') else 'available')
except ImportError as e:
    print("ImportError:", e)
    sys.exit(1)