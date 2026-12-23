from getpass import getpass
from werkzeug.security import generate_password_hash

password = getpass("Nhap mat khau Admin (khong hien ky tu): ")
confirm = getpass("Nhap lai mat khau: ")

if len(password) < 14:
    raise SystemExit("Mat khau nen co it nhat 14 ky tu.")
if password != confirm:
    raise SystemExit("Hai mat khau khong khop.")

print("\nADMIN_PASSWORD_HASH (copy gia tri ben duoi vao Render):\n")
print(generate_password_hash(password))
