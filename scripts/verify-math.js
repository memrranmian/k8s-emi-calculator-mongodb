// Test calculation formula exactly as prescribed
function calculateEMI(principal, rate, months) {
    const r = (rate / 12) / 100;
    const factor = Math.pow(1 + r, months);
    const emi = (principal * r * factor) / (factor - 1);
    const totalPayment = emi * months;
    const totalInterest = totalPayment - principal;

    return {
        emi: Number(emi.toFixed(2)),
        totalPayment: Number(totalPayment.toFixed(2)),
        totalInterest: Number(totalInterest.toFixed(2))
    };
}

// Test case from assignment: P=500000, rate=12, n=24
const result = calculateEMI(500000, 12, 24);
console.log("=== Verification Result for Assignment Test Case (P=500000, 12%, 24 mo) ===");
console.log("Calculated EMI:", result.emi);
console.log("Total Payment:", result.totalPayment);
console.log("Total Interest:", result.totalInterest);

// Expected:
// r = 12 / 1200 = 0.01
// (1.01)^24 = 1.269734648531942
// EMI = 500000 * 0.01 * 1.269734648531942 / (1.269734648531942 - 1) = 23536.74
const expectedEMI = 23536.74;
if (Math.abs(result.emi - expectedEMI) < 0.05) {
    console.log("✅ Math test PASSED! Formula matches specification perfectly.");
} else {
    console.error("❌ Math mismatch: expected", expectedEMI, "got", result.emi);
    process.exit(1);
}
