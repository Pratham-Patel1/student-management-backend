
from fastapi import FastAPI, HTTPException
import psycopg2
from pydantic import BaseModel

app = FastAPI()

# Database connection
connection = psycopg2.connect(
    host="localhost",
    port="5432",
    database="postgres",
    user="postgres",
    password="YOUR_PASSWORD"
)

# Student model
class Student(BaseModel):
    id: int
    name: str
    course: str
from pydantic import BaseModel

class StudentUpdate(BaseModel):
    name: str | None = None
    course: str | None = None

# 1. Get all students
@app.get("/students")
def get_all_students():
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM students")
    rows = cursor.fetchall()

    result = []

    for row in rows:
        result.append({
            "id": row[0],
            "name": row[1],
            "course": row[2]
        })

    cursor.close()
    return result


# 2. Get single student
@app.get("/students/{id}")
def get_single_student(id: int):

    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM students WHERE id = %s",
        (id,)
    )

    row = cursor.fetchone()
    cursor.close()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Student ID Not Found"
        )

    return {
        "id": row[0],
        "name": row[1],
        "course": row[2]
    }


# 3. Create student
@app.post("/students", status_code=201)
def create_student_record(student: Student):

    cursor = connection.cursor()

    try:
        cursor.execute(
            "INSERT INTO students (id, name, course) VALUES (%s, %s, %s)",
            (student.id, student.name, student.course)
        )

        connection.commit()
        cursor.close()

        return {
            "message": "Student Record Successfully Created!",
            "student": student
        }

    except psycopg2.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="Student ID already exists"
        )

    finally:
        cursor.close()
#Update Student Record
@app.put('/students/{id}')
def update_student_record(id: int, student: Student):

    cursor = connection.cursor()

    cursor.execute(
        'UPDATE students SET name=%s, course=%s WHERE id=%s',
        (student.name, student.course, id)
    )

    if cursor.rowcount == 0:
        cursor.close()
        raise HTTPException(status_code=404, detail="Student ID Not Found")

    connection.commit()
    cursor.close()

    return {
        "message": "Student Record Updated Successfully"
    }
#partial Update
@app.patch('/students/{id}')
def partial_update(id: int, student: StudentUpdate):

    cursor = connection.cursor()

    # Get only fields provided by the user
    update_data = student.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No fields provided for update"
        )

    # Check whether student exists
    cursor.execute(
        'SELECT id FROM students WHERE id = %s',
        (id,)
    )

    if cursor.fetchone() is None:
        cursor.close()
        raise HTTPException(
            status_code=404,
            detail="Invalid Student ID"
        )

    # Create update query
    fields = []
    values = []

    for key, value in update_data.items():
        fields.append(f"{key} = %s")
        values.append(value)

    values.append(id)

    query = f"UPDATE students SET {', '.join(fields)} WHERE id = %s"

    try:
        cursor.execute(query, tuple(values))
        connection.commit()

        return {
            "message": "Record Partially Updated Successfully!"
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()

@app.delete('/students/{id}')
def delete_student_record(id: int):

    cursor = connection.cursor()

    try:
        cursor.execute(
            'DELETE FROM students WHERE id = %s',
            (id,)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Student ID Not Found"
            )

        connection.commit()

        return {
            "message": "Student Record Deleted Successfully!"
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
