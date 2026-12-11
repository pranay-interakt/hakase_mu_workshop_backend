// pm2 runs the API: from this folder, `pm2 start ecosystem.config.cjs`, then `pm2 save`.
// Settings come from backend/.env (see .env.example). This file is the
// workshop's own: it does not touch any other app's pm2 setup.
const path = require("path");

module.exports = {
  apps: [
    {
      name: "hakase-workshop-api",
      cwd: __dirname,
      script: path.join(__dirname, ".venv", "bin", "python"),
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
