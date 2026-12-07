"""从项目 Python 环境验证本机 PostgreSQL 的连接和项目账号。"""
import argparse
from getpass import getpass

import psycopg


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5432)
    options = parser.parse_args()
    password = getpass("amm_app password: ")

    try:
        with psycopg.connect(
            host="127.0.0.1",
            port=options.port,
            dbname="amm_lab",
            user="amm_app",
            password=password,
            connect_timeout=5,
        ) as connection:
            database, user = connection.execute(
                "SELECT current_database(), current_user"
            ).fetchone()
    except psycopg.Error as error:
        parser.exit(1, f"PostgreSQL connection failed: {error}\n")

    print(f"Connected to {database} as {user}")


if __name__ == "__main__":
    main()
