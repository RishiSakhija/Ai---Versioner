import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
import difflib
from difflib import SequenceMatcher
import secrets

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", secrets.token_hex(32))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data", "versions")
os.makedirs(DATA_DIR, exist_ok=True)


def get_user_dir():
    """Get or create a unique directory for this user's session"""
    if 'user_id' not in session:
        session['user_id'] = secrets.token_hex(16)
    
    user_dir = os.path.join(DATA_DIR, session['user_id'])
    os.makedirs(user_dir, exist_ok=True)
    return user_dir


@app.route("/", methods=["GET", "POST"])
def index():
    user_dir = get_user_dir()
    
    if request.method == "POST":
        content = request.form.get("content", "").strip()
        version_name = request.form.get("version_name", "").strip()

        if not content:
            flash("❌ Empty versions cannot be saved.", "error")
            return redirect(url_for("index"))

        if not version_name:
            version_name = "Unnamed"

        existing = os.listdir(user_dir)
        for f in existing:
            if f.startswith(f"AI_Versioner_{version_name}_"):
                flash("❌ Version name already exists.", "error")
                return redirect(url_for("index"))

        from datetime import datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"AI_Versioner_{version_name}_{timestamp}.txt"

        with open(os.path.join(user_dir, filename), "w", encoding="utf-8") as f:
            f.write(content)

        flash("✅ Version saved successfully.", "success")
        return redirect(url_for("index"))

    versions = sorted(os.listdir(user_dir), reverse=True)
    return render_template("index.html", versions=versions)


@app.route("/view/<filename>")
def view_version(filename):
    user_dir = get_user_dir()
    path = os.path.join(user_dir, filename)
    
    if not os.path.exists(path):
        flash("❌ File not found.", "error")
        return redirect(url_for("index"))

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    return render_template("view.html", filename=filename, content=content)


@app.route("/delete/<filename>", methods=["POST"])
def delete_version(filename):
    user_dir = get_user_dir()
    path = os.path.join(user_dir, filename)

    if os.path.exists(path):
        os.remove(path)
        flash("🗑️ Version deleted.", "success")
    else:
        flash("❌ Version not found.", "error")

    return redirect(url_for("index"))


@app.route("/compare", methods=["POST"])
def compare_versions():
    user_dir = get_user_dir()
    selected = request.form.getlist("versions")

    if len(selected) < 2 or len(selected) > 5:
        flash("❌ Please select 2–5 versions to compare.", "error")
        return redirect(url_for("index"))

    # Read all selected files
    file_contents = {}
    for file in selected:
        path = os.path.join(user_dir, file)
        if not os.path.exists(path):
            flash(f"❌ File {file} not found.", "error")
            return redirect(url_for("index"))
        
        with open(path, "r", encoding="utf-8") as f:
            file_contents[file] = f.read()

    # For 2 versions, do detailed diff comparison
    if len(selected) == 2:
        file1, file2 = selected[0], selected[1]
        content1_text = file_contents[file1]
        content2_text = file_contents[file2]
        
        # Split by sentences
        import re
        def split_into_sentences(text):
            sentences = re.split(r'(?<=[.!?])\s+', text.strip())
            return [s.strip() for s in sentences if s.strip()]
        
        content1 = split_into_sentences(content1_text)
        content2 = split_into_sentences(content2_text)
        
        # Use SequenceMatcher for better comparison
        matcher = SequenceMatcher(None, content1, content2)
        diff_data = []
        
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'equal':
                for i in range(i1, i2):
                    diff_data.append({
                        'type': 'equal',
                        'left': content1[i],
                        'right': content2[j1 + (i - i1)]
                    })
            elif tag == 'delete':
                for i in range(i1, i2):
                    diff_data.append({
                        'type': 'delete',
                        'left': content1[i],
                        'right': None
                    })
            elif tag == 'insert':
                for j in range(j1, j2):
                    diff_data.append({
                        'type': 'insert',
                        'left': None,
                        'right': content2[j]
                    })
            elif tag == 'replace':
                for idx in range(max(i2-i1, j2-j1)):
                    left_sent = content1[i1+idx] if i1+idx < i2 else None
                    right_sent = content2[j1+idx] if j1+idx < j2 else None
                    
                    if left_sent and right_sent:
                        left_words = left_sent.split()
                        right_words = right_sent.split()
                        
                        word_matcher = SequenceMatcher(None, left_words, right_words)
                        left_html = []
                        right_html = []
                        
                        for w_tag, w_i1, w_i2, w_j1, w_j2 in word_matcher.get_opcodes():
                            if w_tag == 'equal':
                                left_html.extend(left_words[w_i1:w_i2])
                                right_html.extend(right_words[w_j1:w_j2])
                            elif w_tag == 'delete':
                                for word in left_words[w_i1:w_i2]:
                                    left_html.append(f'<mark class="removed-word">{word}</mark>')
                            elif w_tag == 'insert':
                                for word in right_words[w_j1:w_j2]:
                                    right_html.append(f'<mark class="added-word">{word}</mark>')
                            elif w_tag == 'replace':
                                for word in left_words[w_i1:w_i2]:
                                    left_html.append(f'<mark class="removed-word">{word}</mark>')
                                for word in right_words[w_j1:w_j2]:
                                    right_html.append(f'<mark class="added-word">{word}</mark>')
                        
                        diff_data.append({
                            'type': 'modified',
                            'left': ' '.join(left_html),
                            'right': ' '.join(right_html)
                        })
                    elif left_sent:
                        diff_data.append({
                            'type': 'delete',
                            'left': left_sent,
                            'right': None
                        })
                    elif right_sent:
                        diff_data.append({
                            'type': 'insert',
                            'left': None,
                            'right': right_sent
                        })
        
        return render_template(
            "compare_diff.html",
            file1=file1,
            file2=file2,
            diff_data=diff_data,
            content1=content1_text,
            content2=content2_text
        )
    
    # For 3+ versions, show side-by-side table
    else:
        contents = []
        max_lines = 0

        for file in selected:
            lines = file_contents[file].splitlines()
            contents.append(lines)
            max_lines = max(max_lines, len(lines))

        for i in range(len(contents)):
            while len(contents[i]) < max_lines:
                contents[i].append("")

        return render_template(
            "compare.html",
            filenames=selected,
            contents=contents,
            max_lines=max_lines
        )


@app.route("/clear-session", methods=["POST"])
def clear_session():
    """Allow users to clear their session and start fresh"""
    if 'user_id' in session:
        user_dir = os.path.join(DATA_DIR, session['user_id'])
        # Delete user's files
        if os.path.exists(user_dir):
            import shutil
            shutil.rmtree(user_dir)
        session.clear()
        flash("✅ Session cleared! Starting fresh.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)
