# dist/

打包成品放在这里：`体测记录.exe`（约 59 MB）。

**这个目录里的 exe 不入库**（`.gitignore` 已排除 `*.exe`），因为它是纯构建产物，
提交 59 MB 二进制会让仓库永久臃肿，而且每次改一行代码版本就多一份。

## 怎么重新生成

```bat
cd ..\src
build.bat
```

或手动：

```bat
cd ..\src
python -m pip install -r requirements.txt
python gen_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "体测记录" --icon "assets\icon.ico" --add-data "assets;assets" ^
    --hidden-import matplotlib.backends.backend_tkagg ^
    --hidden-import sqlcipher3 --hidden-import sqlcipher3.dbapi2 ^
    --collect-binaries sqlcipher3 ^
    --collect-submodules cryptography --collect-binaries cryptography ^
    --exclude-module PySide6 --exclude-module PySide2 ^
    --exclude-module PyQt5 --exclude-module PyQt6 ^
    --exclude-module matplotlib.backends.backend_qtagg ^
    --exclude-module matplotlib.backends.backend_qt5agg ^
    main.py
```

打包后务必跑一次自检，确认加密后端真的进了 exe：

```bat
体测记录.exe --selftest
```

详见 [`../docs/打包与分发.md`](../docs/打包与分发.md)。
