import json
import os
from pathlib import Path

class ConfigService:
    def __init__(self, app_name="SupremeCourtDownloader"):
        self.app_name = app_name
        self.config_dir = Path.home() / ".config" / self.app_name
        self.config_path = self.config_dir / "config.json"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config = self.load_config()

    def load_config(self):
        if not self.config_path.exists():
            return {}
        try:
            with open(self.config_path, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {}

    def save_config(self, config_data=None):
        if config_data:
            self.config.update(config_data)
        
        try:
            with open(self.config_path, 'w') as f:
                json.dump(self.config, f, indent=4)
        except IOError as e:
            print(f"Error: Could not write to config file at {self.config_path}: {e}")

    def get(self, key, default=None):
        return self.config.get(key, default)

    def set(self, key, value):
        self.config[key] = value
        self.save_config()
