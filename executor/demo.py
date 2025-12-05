import sys
from PySide6.QtWidgets import QApplication, QMainWindow
from ui_greet import Ui_MainWindow  # 导入生成的 UI 类


class GreetApp(QMainWindow, Ui_MainWindow):
    def __init__(self):
        super().__init__()
        self.setupUi(self)  # 初始化 Designer 设计的界面

        # 连接按钮点击事件
        self.greet_button.clicked.connect(self.on_greet)

    def on_greet(self):
        name = self.name_input.text().strip()
        if name:
            self.result_label.setText(f"你好，{name}！")
        else:
            self.result_label.setText("请输入名字！")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = GreetApp()
    window.show()
    sys.exit(app.exec())