function downloadQR() {
    const link = document.createElement("a");
    link.href = "/static/qr.png";
    link.download = "qr-code.png";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}
