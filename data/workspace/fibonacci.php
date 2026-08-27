<?php
function fibonacci($n) {
    if ($n <= 1) {
        return $n;
    }
    
    $a = 0;
    $b = 1;
    
    for ($i = 2; $i <= $n; $i++) {
        $temp = $a + $b;
        $a = $b;
        $b = $temp;
    }
    
    return $b;
}

echo "The first 20 Fibonacci numbers are:\n";

for ($i = 0; $i < 20; $i++) {
    echo "F($i) = " . fibonacci($i) . "\n";
}
?>