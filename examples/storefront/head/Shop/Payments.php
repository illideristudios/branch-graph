<?php
namespace Shop;

class Payments
{
    public static function charge(int $cents, string $token): array
    {
        if ($cents <= 0 || $token === '') {
            throw new \InvalidArgumentException('cannot charge');
        }
        return ['cents' => $cents, 'status' => 'captured'];
    }
}
