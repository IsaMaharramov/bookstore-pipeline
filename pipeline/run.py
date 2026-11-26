from pipeline.db import connect, create_schema


def main():
    with connect() as conn:
        create_schema(conn)
    print("schema ready")


if __name__ == "__main__":
    main()
