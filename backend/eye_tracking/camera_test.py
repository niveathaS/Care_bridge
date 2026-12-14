
import cv2

camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

# Set camera resolution
camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not camera.isOpened():
    print("Camera unavailable")
    exit()

print("CAREBRIDGE camera started. Press Q to exit.")

while True:
    success, frame = camera.read()

    if not success:
        print("Frame not received. Retrying...")
        continue

    cv2.imshow("CAREBRIDGE - Patient Camera", frame)

    key = cv2.waitKey(1) & 0xFF

    if key == ord("q"):
        break

camera.release()
cv2.destroyAllWindows()
