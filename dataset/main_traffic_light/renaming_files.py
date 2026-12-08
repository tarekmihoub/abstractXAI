from pathlib import Path

# Folder containing the images
folder = Path(r"C:\Users\telmihoub\Documents\traffic_images\right_left_night")  # Change this path

# Supported image extensions
image_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff", ".webp"}

# Get image files and sort them alphabetically
image_files = sorted(
    [f for f in folder.iterdir() if f.suffix.lower() in image_extensions]
)

# Rename files
for i, file in enumerate(image_files, start=26):
    new_name = f"image_{i}{file.suffix.lower()}"
    new_path = folder / new_name

    print(f"{file.name} -> {new_name}")
    file.rename(new_path)

print("Renaming completed.")