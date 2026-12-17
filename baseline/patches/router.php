<?php
$_SERVER['HTTP_HOST'] = 'www.artic.edu';
$_SERVER['SERVER_NAME'] = 'www.artic.edu';
$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$public = getenv('LARAVEL_PUBLIC');
if (!$public) {
    foreach ([__DIR__ . '/laravel/public', __DIR__ . '/public', dirname(__DIR__) . '/laravel/public'] as $candidate) {
        if (is_file($candidate . '/index.php')) { $public = $candidate; break; }
    }
}
if (!$public) { http_response_code(500); exit("Cannot locate Laravel public directory; set LARAVEL_PUBLIC.\n"); }
$file = $public . $path;
if ($path !== '/' && is_file($file)) {
    return false;
}
require $public . '/index.php';
