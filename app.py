import config

connex_app = config.connex_app
connex_app.add_api(config.basedir / "swagger.yml")

if __name__ == "__main__":
    connex_app.run(host="0.0.0.0", port=8000)
