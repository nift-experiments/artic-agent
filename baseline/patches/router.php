<?php
$_SERVER['HTTP_HOST'] = 'www.artic.edu';
$_SERVER['SERVER_NAME'] = 'www.artic.edu';
$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$file = __DIR__ . '/laravel/public' . $path;
if ($path !== '/' && is_file($file)) {
    return false;
}
require __DIR__ . '/laravel/public/index.php';
