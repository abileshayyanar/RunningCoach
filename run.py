from app import create_app

app = create_app()

if __name__ == "__main__":
    # 0.0.0.0 lets phones on the same Wi-Fi reach the app.
    # debug is off because the debug console must never be reachable by others.
    app.run(host="0.0.0.0", port=5000, debug=False)
