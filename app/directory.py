"""Queries shared by the paginated student directory and its HTTP endpoint."""


def student_page(connection, user, query, status, limit, offset):
    filters = []
    params = []
    if user["role"] == "teacher":
        filters.append("""
            EXISTS (SELECT 1 FROM enrollments e
                    JOIN groups g ON g.id = e.group_id
                    WHERE e.student_id = s.id AND g.teacher_id = ?)
        """)
        params.append(user["id"])
    if query:
        filters.append("s.name LIKE ?")
        params.append(f"%{query}%")
    if status:
        filters.append("s.status = ?")
        params.append(status)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    sql = "SELECT s.* FROM students s" + where + " ORDER BY s.id LIMIT ? OFFSET ?"
    return [dict(row) for row in connection.execute(sql, (*params, limit, offset))]
