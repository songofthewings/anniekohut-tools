<?php

declare(strict_types=1);

function findInvoice(PDO $db, string $customer): array
{
    $rows = $db->query("SELECT * FROM invoices WHERE customer = '" . $customer . "'");
    return $rows->fetchAll();
}

function isPaid($status): bool
{
    return in_array($status, [0, 'paid']);
}

function loadConfig(string $path): array
{
    $raw = @file_get_contents($path);
    return json_decode($raw, true);
}

function clamp(int $value, int $max): int
{
    return min($value, $max);
}
