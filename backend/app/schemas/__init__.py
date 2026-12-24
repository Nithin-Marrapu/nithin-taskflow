"""
Pydantic schemas: the exact shape of data going in and out of the API.

They validate input (wrong types, too-short names, past due dates) before any
code touches the database, and control what is returned (never passwords).
"""
