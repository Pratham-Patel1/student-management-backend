
import os
import logging
from contextlib import contextmanager

import psycopg2
from psycopg2 import sql
from dotenv import load_dotenv

from fastapi import FastAPI, HTTPException, status, Path
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ConfigDict


# =====================================================
# 1. CONFIGURATION
# =====================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

load_dotenv(os.path.join(BASE_DIR, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is missing from backend .env file."
    )


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s"
)

logger = logging.getLogger(__name__)


# =====================================================
# 2. FASTAPI APPLICATION
# =====================================================

app = FastAPI(
    title="Student Management API",
    description="Student CRUD application using FastAPI and Neon PostgreSQL",
    version="1.0.0"
)


# =====================================================
# 3. CORS CONFIGURATION
# =====================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://student-management-frontend-ivory-three.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =====================================================
# 4. DATABASE CONNECTION
# =====================================================

@contextmanager
def get_db_connection():

    conn = None

    try:

        conn = psycopg2.connect(
            DATABASE_URL,
            connect_timeout=10
        )

        yield conn

        conn.commit()

    except Exception:

        if conn is not None:
            conn.rollback()

        raise

    finally:

        if conn is not None:
            conn.close()


# =====================================================
# 5. SYNCHRONIZE POSTGRESQL IDENTITY SEQUENCE
# =====================================================

def sync_student_id_sequence(cursor):

    """
    Keep the automatic identity sequence ahead of
    manually inserted or updated student IDs.

    The sequence is never moved backwards.
    """

    cursor.execute(
        """
        SELECT pg_get_serial_sequence(
            'public.students',
            'id'
        )
        """
    )

    result = cursor.fetchone()

    if not result or not result[0]:

        raise RuntimeError(
            "Student ID identity sequence was not found."
        )

    sequence_name = result[0]

    # Read the current sequence value safely.
    # pg_get_serial_sequence returns the actual sequence name.

    sequence_parts = [
        part.replace('"', '')
        for part in sequence_name.split(".")
    ]

    cursor.execute(
        sql.SQL("SELECT last_value FROM {}").format(
            sql.Identifier(*sequence_parts)
        )
    )

    last_value = cursor.fetchone()[0]

    # Find the highest existing student ID.

    cursor.execute(
        """
        SELECT COALESCE(MAX(id), 0)
        FROM public.students
        """
    )

    max_id = cursor.fetchone()[0]

    # Do not move the sequence backwards.

    new_sequence_value = max(last_value, max_id, 1)

    cursor.execute(
        """
        SELECT setval(
            %s::regclass,
            %s,
            true
        )
        """,
        (sequence_name, new_sequence_value)
    )


# =====================================================
# 6. PYDANTIC MODELS
# =====================================================

class StudentCreate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # Optional manually supplied ID.
    # None means PostgreSQL generates the ID.

    id: int | None = Field(
        default=None,
        gt=0
    )

    name: str = Field(
        min_length=1,
        max_length=100
    )

    course: str = Field(
        min_length=1,
        max_length=100
    )


class StudentUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # Optional new ID during editing.

    id: int | None = Field(
        default=None,
        gt=0
    )

    name: str = Field(
        min_length=1,
        max_length=100
    )

    course: str = Field(
        min_length=1,
        max_length=100
    )


class StudentPatch(BaseModel):

    model_config = ConfigDict(extra="forbid")

    id: int | None = Field(
        default=None,
        gt=0
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    course: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )


# =====================================================
# 7. COMMON HELPER FUNCTIONS
# =====================================================

def clean_value(value: str) -> str:

    value = value.strip()

    if not value:

        raise HTTPException(
            status_code=422,
            detail="Name and course cannot be empty."
        )

    return value


def student_response(row):

    return {
        "id": row[0],
        "name": row[1],
        "course": row[2]
    }


# =====================================================
# 8. ROOT ENDPOINT
# =====================================================

@app.get("/")
def home():

    return {
        "message": "Welcome to Student Management API",
        "status": "running"
    }


# =====================================================
# 9. DATABASE HEALTH CHECK
# =====================================================

@app.get("/health/db")
def database_health():

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                cursor.execute("SELECT 1")

                cursor.fetchone()

        return {
            "status": "healthy",
            "database": "connected"
        }

    except psycopg2.Error:

        logger.exception(
            "Database connection failed"
        )

        raise HTTPException(
            status_code=503,
            detail="Database connection failed."
        )


# =====================================================
# 10. GET ALL STUDENTS
# =====================================================

@app.get("/students")
def get_all_students():

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT id, name, course
                    FROM public.students
                    ORDER BY id
                    """
                )

                rows = cursor.fetchall()

        return [
            student_response(row)
            for row in rows
        ]

    except psycopg2.Error:

        logger.exception(
            "Failed to retrieve students"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve students."
        )


# =====================================================
# 11. GET STUDENT BY ID
# =====================================================

@app.get("/students/{student_id}")
def get_single_student(
    student_id: int = Path(gt=0)
):

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT id, name, course
                    FROM public.students
                    WHERE id = %s
                    """,
                    (student_id,)
                )

                row = cursor.fetchone()

                if row is None:

                    raise HTTPException(
                        status_code=404,
                        detail="Student not found."
                    )

        return student_response(row)

    except psycopg2.Error:

        logger.exception(
            "Failed to retrieve student"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve student."
        )


# =====================================================
# 12. CREATE STUDENT
# =====================================================

@app.post(
    "/students",
    status_code=status.HTTP_201_CREATED
)
def create_student(student: StudentCreate):

    name = clean_value(student.name)

    course = clean_value(student.course)

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                if student.id is None:

                    # Automatically generate student ID.

                    cursor.execute(
                        """
                        INSERT INTO public.students
                            (name, course)
                        VALUES
                            (%s, %s)
                        RETURNING id, name, course
                        """,
                        (name, course)
                    )

                else:

                    # Insert manually provided ID.

                    cursor.execute(
                        """
                        INSERT INTO public.students
                            (id, name, course)
                        VALUES
                            (%s, %s, %s)
                        RETURNING id, name, course
                        """,
                        (student.id, name, course)
                    )

                # Fetch the inserted student before
                # running any other query.

                row = cursor.fetchone()

                # Synchronize after a manual ID.

                if student.id is not None:

                    sync_student_id_sequence(cursor)

        logger.info(
            "Student created successfully: ID=%s",
            row[0]
        )

        return student_response(row)

    except psycopg2.errors.UniqueViolation as e:

        logger.warning(
            "Duplicate student ID. Constraint: %s",
            e.diag.constraint_name
        )

        raise HTTPException(
            status_code=409,
            detail="Student ID already exists."
        ) from e

    except psycopg2.Error as e:

        logger.exception(
            "Student creation failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to create student."
        ) from e


# =====================================================
# 13. UPDATE STUDENT - PUT
# =====================================================

@app.put("/students/{student_id}")
def update_student(
    student_id: int,
    student: StudentUpdate
):

    if student_id <= 0:

        raise HTTPException(
            status_code=422,
            detail="Invalid student ID."
        )

    name = clean_value(student.name)

    course = clean_value(student.course)

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                cursor.execute(
                    """
                    UPDATE public.students
                    SET id = COALESCE(%s, id),
                        name = %s,
                        course = %s
                    WHERE id = %s
                    RETURNING id, name, course
                    """,
                    (
                        student.id,
                        name,
                        course,
                        student_id
                    )
                )

                row = cursor.fetchone()

                if row is None:

                    raise HTTPException(
                        status_code=404,
                        detail="Student not found."
                    )

                # Synchronize after changing ID.

                if student.id is not None:

                    sync_student_id_sequence(cursor)

        logger.info(
            "Student updated successfully: ID=%s",
            row[0]
        )

        return student_response(row)

    except psycopg2.errors.UniqueViolation as e:

        logger.warning(
            "Student update conflict: %s",
            e.diag.constraint_name
        )

        raise HTTPException(
            status_code=409,
            detail="The new student ID already exists."
        ) from e

    except psycopg2.Error as e:

        logger.exception(
            "Student update failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to update student."
        ) from e


# =====================================================
# 14. PARTIAL UPDATE STUDENT - PATCH
# =====================================================

@app.patch("/students/{student_id}")
def update_student_partial(
    student_id: int,
    student: StudentPatch
):

    updates = student.model_dump(
        exclude_unset=True,
        exclude_none=True
    )

    if not updates:

        raise HTTPException(
            status_code=422,
            detail="Provide at least one field to update."
        )

    allowed_fields = {
        "id",
        "name",
        "course"
    }

    if not set(updates).issubset(allowed_fields):

        raise HTTPException(
            status_code=400,
            detail="Invalid update field."
        )

    # Clean text fields.

    for field in ("name", "course"):

        if field in updates:

            updates[field] = clean_value(
                updates[field]
            )

    # Fields are selected only from the whitelist above.
    # Values remain parameterized.

    set_clause = ", ".join(
        f"{field} = %s"
        for field in updates
    )

    values = list(updates.values())

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                query = f"""
                    UPDATE public.students
                    SET {set_clause}
                    WHERE id = %s
                    RETURNING id, name, course
                """

                cursor.execute(
                    query,
                    (*values, student_id)
                )

                row = cursor.fetchone()

                if row is None:

                    raise HTTPException(
                        status_code=404,
                        detail="Student not found."
                    )

                if "id" in updates:

                    sync_student_id_sequence(cursor)

        return student_response(row)

    except psycopg2.errors.UniqueViolation as e:

        raise HTTPException(
            status_code=409,
            detail="Student ID already exists."
        ) from e

    except psycopg2.Error as e:

        logger.exception(
            "Partial student update failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to update student."
        ) from e


# =====================================================
# 15. DELETE STUDENT
# =====================================================

@app.delete("/students/{student_id}")
def delete_student(
    student_id: int = Path(gt=0)
):

    try:

        with get_db_connection() as conn:

            with conn.cursor() as cursor:

                cursor.execute(
                    """
                    DELETE FROM public.students
                    WHERE id = %s
                    RETURNING id
                    """,
                    (student_id,)
                )

                deleted = cursor.fetchone()

                if deleted is None:

                    raise HTTPException(
                        status_code=404,
                        detail="Student not found."
                    )

        logger.info(
            "Student deleted successfully: ID=%s",
            deleted[0]
        )

        return {
            "message": "Student deleted successfully.",
            "id": deleted[0]
        }

    except psycopg2.Error as e:

        logger.exception(
            "Student deletion failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to delete student."
        ) from e
