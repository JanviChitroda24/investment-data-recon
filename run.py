# Author: Janvi Chitroda
# Copyright (c) 2026 Janvi Chitroda. All rights reserved.
# Project: Investment Data Recon — Portfolio
# Unauthorized copying or redistribution of this content is prohibited.

"""dbt reads env_var() from the process and never loads .env itself."""
import subprocess, sys
from dotenv import load_dotenv

load_dotenv()  # profiles.yml fails closed unless these vars exist before dbt starts

def dbt(args):
    cmd = ["dbt", *args, "--profiles-dir", "."]
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True)

if __name__ == "__main__" and sys.argv[1:2] == ["dbt"]:
    dbt(sys.argv[2:])
