// pm2 runs the API: from this folder, `pm2 start ecosystem.config.cjs`, then `pm2 save`.
// Settings come from .env (see .env.example). This file is the workshop's
// own: it does not touch any other app's pm2 setup.
const fs = require("fs");
const path = require("path");

const python = path.join(__dirname, ".venv", "bin", "python");
if (!fs.existsSync(python)) {
  throw new Error(
    "No .venv in " + __dirname + ". First run:\n" +
    "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  );
}
fs.mkdirSync(path.join(__dirname, "logs"), { recursive: true });

module.exports = {
  apps: [
    {
      name: "hakase-workshop-api",
      cwd: __dirname,
      script: python,
      args: "-m workshop serve",
      interpreter: "none",
      autorestart: true,
      max_restarts: 20,
      restart_delay: 2000,
      max_memory_restart: "400M",
      out_file: path.join(__dirname, "logs", "api.out.log"),
      error_file: path.join(__dirname, "logs", "api.err.log"),
      time: true,
    },
  ],
};
