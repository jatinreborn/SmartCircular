import pytest
from sqlalchemy import inspect
from flask_migrate import upgrade

from app import create_app
from app.extensions import db
from config import TestConfig


@pytest.mark.parametrize("populated", [False, True])
def test_additive_upgrade(tmp_path, populated):
    class Local(TestConfig):
        UPLOAD_FOLDER = str(tmp_path)
    app = create_app(Local)
    with app.app_context():
        if populated:
            new = {"recipient_engagement", "notification_reads", "circular_revisions", "signature_reviews"}
            db.metadata.create_all(db.engine, tables=[t for t in db.metadata.sorted_tables if t.name not in new])
            with db.engine.begin() as conn:
                for sql in [
                    "CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)",
                    "INSERT INTO alembic_version VALUES ('local_baseline')",
                    "INSERT INTO users VALUES (1,'test@example.invalid','unused','student',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                    "INSERT INTO student_profiles (id,user_id,full_name,usn,branch,semester,academic_year,created_at,updated_at) VALUES (2,1,'Demo','A','CSE',5,'Demo',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                    "INSERT INTO circulars (id,title,original_filename,stored_file_path,source_type,uploaded_by_id,processing_status,publication_status,created_at,updated_at) VALUES (3,'A','a.txt','a','txt',1,'APPROVED','PUBLISHED',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                    "INSERT INTO circular_recipients (id,student_id,circular_id,matching_status,created_at) VALUES (4,2,3,'selected',CURRENT_TIMESTAMP)",
                    "INSERT INTO student_tasks (id,student_id,circular_id,task_description,status,completed_at,created_at,updated_at) VALUES (5,2,3,'Done','completed','2026-01-01',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
                ]:
                    conn.exec_driver_sql(sql)
        if populated:
            client = app.test_client()
            for path in ("/student/", "/admin/analytics", "/admin/circulars/8/review", "/health"):
                response = client.get(path)
                assert response.status_code == 503
                for table in new:
                    assert table in response.text
                assert "db upgrade -d migrations/phase3c" in response.text
                assert "Traceback" not in response.text
            assert new.isdisjoint(inspect(db.engine).get_table_names())
        if populated:
            upgrade(directory="migrations/phase3c", revision="phase3c_01")
            assert "signature_reviews" not in inspect(db.engine).get_table_names()
        for _ in range(2):
            upgrade(directory="migrations/phase3c")
        assert app.test_client().get("/health").json == {"status": "ok"}
        assert set(db.metadata.tables) <= set(inspect(db.engine).get_table_names())
        if populated:
            with db.engine.connect() as conn:
                assert conn.exec_driver_sql("SELECT * FROM alembic_version").scalar() == "local_baseline"
                assert conn.exec_driver_sql("SELECT completed_at FROM student_tasks WHERE id=5").scalar() == "2026-01-01"
                assert conn.exec_driver_sql("SELECT matching_status FROM circular_recipients WHERE id=4").scalar() == "selected"
                assert conn.exec_driver_sql("SELECT COUNT(*) FROM signature_reviews").scalar() == 0



def test_incomplete_baseline_is_refused(tmp_path, caplog):
    class Local(TestConfig):
        UPLOAD_FOLDER = str(tmp_path)

    with create_app(Local).app_context():
        with db.engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            conn.exec_driver_sql("INSERT INTO users VALUES (17)")
        # Flask-Migrate logs the refusal and turns RuntimeError into exit code 1.
        with pytest.raises(SystemExit) as error:
            upgrade(directory="migrations/phase3c")
        assert error.value.code == 1
        assert "Incompatible schema for users" in caplog.text
        assert "notification_reads" not in inspect(db.engine).get_table_names()
        with db.engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT id FROM users").scalar() == 17


def test_migration_cli(tmp_path):
    class Local(TestConfig):
        UPLOAD_FOLDER = str(tmp_path)
        SQLALCHEMY_DATABASE_URI = "sqlite:///" + (tmp_path / "trial.db").as_posix()

    app = create_app(Local)
    runner = app.test_cli_runner()
    for command in ("upgrade", "current"):
        result = runner.invoke(args=["db", command, "-d", "migrations/phase3c"])
        assert result.exit_code == 0, result.output
    # Alembic writes its status to its own stream. Verify the persisted revision directly.
    with app.app_context(), db.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM smartcircular_phase3c_version").scalars().all() == ["phase3c_02"]
        assert set(db.metadata.tables) <= set(inspect(conn).get_table_names())



def test_mysql_schema_sql_compiles():
    """Offline dialect check only. No server or configured database connection."""
    from sqlalchemy import create_mock_engine

    statements = []

    def capture(statement, *args, **kwargs):
        statements.append(str(statement.compile(dialect=engine.dialect)))

    engine = create_mock_engine("mysql+pymysql://", capture)
    db.metadata.create_all(engine, checkfirst=False)
    ddl = "\n".join(statements)
    for table in ("recipient_engagement", "notification_reads", "circular_revisions", "signature_reviews"):
        assert f"CREATE TABLE {table}" in ddl
    assert "FOREIGN KEY(previous_id) REFERENCES circulars (id)" in ddl
    assert "PRIMARY KEY (recipient_id, event_key)" in ddl
