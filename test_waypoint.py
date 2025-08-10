from utils.find_icons import find_icon_on_screen

def main():
    icons = ["question.png", "star.png", "sword.png"]

    for icon in icons:
        coords = find_icon_on_screen(icon)
        if coords:
            print(f"{icon}: Found at {coords}")
        else:
            print(f"{icon}: Not found on screen")

if __name__ == "__main__":
    main()
