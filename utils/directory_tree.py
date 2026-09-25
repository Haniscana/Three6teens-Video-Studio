# utils/directory_tree.py

import os

def print_tree(start_path, prefix=""):
    try:
        items = sorted(os.listdir(start_path))
    except PermissionError:
        return

    for index, item in enumerate(items):
        path = os.path.join(start_path, item)
        is_last = index == len(items) - 1

        connector = "└── " if is_last else "├── "
        print(prefix + connector + item)

        if os.path.isdir(path):
            extension = "    " if is_last else "│   "
            print_tree(path, prefix + extension)


if __name__ == "__main__":
    base_path = r"C:\Users\djric\Documents\versions\john video\john_video_package\services"
    print(f"\n📁 Directory Tree: {base_path}\n")
    print_tree(base_path)