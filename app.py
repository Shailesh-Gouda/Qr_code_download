from flask import Flask, render_template, request, redirect, url_for
import qrcode

app = Flask(__name__)

@app.route("/", methods=["GET"])
def index():
    return render_template("index.html", qr=False)

@app.route("/generate", methods=["POST"])
def generate_qr():
    data = request.form.get("qr_code")

    if not data:
        return redirect(url_for("index"))

    qr = qrcode.make(data)
    qr.save("static/qr.png")

    return render_template("index.html", qr=True)

if __name__ == "__main__":
    app.run(debug=True)
