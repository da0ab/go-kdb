# go-kdb
KeePass database generation script


```pip install pykeepass
```

```
   python3  go-kdb.py
```
Читает input.txt с блоками вида:

```
Сайт site.ru
sftp
сервер 10.111.0.11 
пользователь sftp-login
пароль sftp-password

БД mysql + PhpMyAdmin
http://pma.site.ru 
сервер БД 22.222.0.22 порт 3333
База данных mysql-name
пользователь mysql-login
пароль mysql-password

админка
логин cms-login
пароль cms-password

-----

Сайт site2.ru
```

Разделитель -----

База на выходе output.kdbx

### jaiba

https://github.com/rama-oi/jaiba

```
cargo install jaiba
```

```
   python3  filezilla-4-tideftp.py
```


### TideFTP

https://github.com/allisonhere/TideFTP

```
curl -fsSL https://raw.githubusercontent.com/allisonhere/TideFTP/main/install.sh | sh
```

### FileZilla

```
python go-filezilla.py input.txt sitemanager.xm
```

