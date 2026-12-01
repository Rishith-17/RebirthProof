# CONTROLLED FIXTURE: deliberately insecure helper for scanner tests. Never run it.
import hashlib
import pickle
import subprocess

AWS_ACCESS_KEY_ID = "AKIAFAKEFAKEFAKE5678"
db_password = "Sup3rFakePass"


def run_report(name):
    return subprocess.run("report " + name, shell=True)


def load(blob):
    return pickle.loads(blob)


def calc(expr):
    return eval(expr)


def digest(x):
    return hashlib.md5(x).hexdigest()
