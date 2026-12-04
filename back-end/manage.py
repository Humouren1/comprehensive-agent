"""Explicit schema initialization and interactive account provisioning."""

import argparse
import getpass
from pathlib import Path

import pymysql
from pydantic import ValidationError

from app.database import Database, repository
from app.schemas import LoginRequest
from app.security import hash_password

SQL_DIR = Path(__file__).parent / "sql"
REQUIRED_COLUMNS = {"id", "name", "email", "password_hash", "is_active", "created_at"}


def execute_sql(cursor, filename: str):
    text = "\n".join(line for line in (SQL_DIR / filename).read_text().splitlines() if not line.lstrip().startswith("--"))
    for statement in text.split(";"):
        if statement.strip():
            cursor.execute(statement)


def init_db():
    with Database().connection() as connection, connection.cursor() as cursor:
        cursor.execute("SHOW TABLES LIKE 'use_data'")
        if cursor.fetchone():
            cursor.execute("SHOW COLUMNS FROM use_data")
            columns = {row["Field"]: row for row in cursor.fetchall()}
            if not REQUIRED_COLUMNS.issubset(columns):
                cursor.execute("SELECT COUNT(*) AS count FROM use_data")
                count = cursor.fetchone()["count"]
                if (set(columns) != {"id", "name"} or count != 0
                        or columns["id"]["Key"] or not columns["id"]["Type"].startswith("int")
                        or columns["name"]["Type"] != "varchar(255)"):
                    raise RuntimeError("现有 use_data 结构或数据与预期不符，已停止自动迁移，请先人工核对。")
                execute_sql(cursor, "migrate_use_data.sql")
                print("已为现有空 use_data 表添加登录字段。")
        execute_sql(cursor, "schema.sql")
        execute_sql(cursor, "chat_schema.sql")
    print("数据库结构已就绪：use_data、auth_sessions、ai_conversations、ai_messages。")


def create_user(email: str, name: str | None):
    password = getpass.getpass("设置登录密码（至少 12 个字符）：")
    if not 12 <= len(password) <= 1024:
        raise ValueError("密码长度必须为 12–1024 个字符。")
    if getpass.getpass("再次输入密码：") != password:
        raise ValueError("两次输入的密码不一致。")
    credentials = LoginRequest(email=email, password=password)
    normalized_email = str(credentials.email)
    display_name = name or normalized_email.split("@")[0]
    if len(display_name) > 255:
        raise ValueError("名称不能超过 255 个字符。")
    user_id = repository.create_user(normalized_email, hash_password(password), display_name)
    print(f"账户已创建：{normalized_email}（ID: {user_id}）。现在可以在前端登录。")


def main():
    parser = argparse.ArgumentParser(description="登录服务管理工具")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="初始化表；只自动迁移已确认结构的空表")
    create = commands.add_parser("create-user", help="创建网页登录账户，密码交互输入")
    create.add_argument("--email", required=True)
    create.add_argument("--name")
    args = parser.parse_args()
    try:
        if args.command == "init-db":
            init_db()
        else:
            create_user(args.email, args.name)
    except pymysql.IntegrityError:
        parser.exit(1, "账户创建失败：邮箱已存在，或数据库约束不匹配。\n")
    except pymysql.MySQLError as error:
        parser.exit(1, f"数据库操作失败（{type(error).__name__}），请检查 MySQL 服务、.env 和表结构。\n")
    except ValidationError:
        parser.exit(1, "邮箱或密码格式不正确。\n")
    except (ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
