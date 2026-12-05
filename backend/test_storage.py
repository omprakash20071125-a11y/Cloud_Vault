from app.s3_client import check_storage_connection

if check_storage_connection():
    print("Storage connection successful!")
else:
    print("Storage connection failed!")