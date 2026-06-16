import os
import gradio as gr
import json
import tempfile
import re
from datetime import datetime
from pathlib import Path
from pygments.lexers import get_lexer_by_name, guess_lexer, get_all_lexers
from pygments.formatters import HtmlFormatter
from pygments import highlight
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
# pyrefly: ignore [missing-import]
from openai import OpenAI
from dotenv import load_dotenv

# Load environment variables from .env file if available (useful for local development)
load_dotenv()

# --------------------------------------------------
# Hugging Face Inference Provider Configuration
# --------------------------------------------------
hf_token = os.environ.get("HF_TOKEN", "")

if hf_token:
    client = OpenAI(
        base_url="https://router.huggingface.co/v1",
        api_key=hf_token,
    )
else:
    client = None

MODEL_NAME = "Qwen/Qwen2.5-Coder-32B-Instruct:nscale"

# --------------------------------------------------
# Example Codes Database
# --------------------------------------------------
EXAMPLE_CODES = {
    "Python - Factorial": """def factorial(n):
    if n == 0:
        return 1
    return n * factorial(n - 1)

print(factorial(5))""",
    
    "Java - Hello World": """public class Main {
    public static void main(String[] args) {
        System.out.println("Hello, World!");
    }
}""",
    
    "JavaScript - Array Filter": """const numbers = [1, 2, 3, 4, 5];
const even = numbers.filter(n => n % 2 === 0);
console.log(even);""",
    
    "C++ - Sum Array": """#include <iostream>
using namespace std;

int main() {
    int arr[] = {1, 2, 3, 4, 5};
    int sum = 0;
    for(int i = 0; i < 5; i++)
        sum += arr[i];
    cout << sum;
    return 0;
}"""
}

# --------------------------------------------------
# Helper Functions
# --------------------------------------------------

def detect_language(code):
    """Detect programming language with intelligent confidence score"""
    try:
        # Language-specific keyword patterns (exact and partial matches)
        patterns = {
            'Python': {
                'keywords': ['def ', 'class ', 'import ', 'from ', 'if __name__', 'print(', 'self', 'elif ', 'except'],
                'extensions': ['.py'],
                'description': 'Python'
            },
            'Java': {
                'keywords': ['public class', 'public static void main', 'System.out', 'String[]', 'new ', 'private ', 'protected '],
                'extensions': ['.java'],
                'description': 'Java'
            },
            'JavaScript': {
                'keywords': ['function ', 'const ', 'let ', 'var ', 'console.log', '=>', 'async ', 'await', 'import {', 'export '],
                'extensions': ['.js'],
                'description': 'JavaScript'
            },
            'C++': {
                'keywords': ['#include', 'using namespace', 'std::', 'cout', 'cin', 'int main', 'void ', '::'],
                'extensions': ['.cpp', '.cc'],
                'description': 'C++'
            },
            'C': {
                'keywords': ['#include', 'int main', 'printf', 'scanf', 'void ', 'struct '],
                'extensions': ['.c'],
                'description': 'C'
            },
            'SQL': {
                'keywords': ['SELECT', 'FROM', 'WHERE', 'INSERT', 'UPDATE', 'DELETE', 'CREATE TABLE'],
                'extensions': ['.sql'],
                'description': 'SQL'
            }
        }
        
        # Count keyword matches for each language
        scores = {}
        for lang, pattern in patterns.items():
            score = 0
            for keyword in pattern['keywords']:
                # Case-insensitive count for keywords
                score += code.lower().count(keyword.lower())
            scores[lang] = score
        
        # Find the language with highest score
        detected_lang = max(scores, key=scores.get)
        keyword_count = scores[detected_lang]
        
        # Calculate confidence based on keyword matches
        if keyword_count == 0:
            # Fall back to Pygments if no keywords matched
            lexer = guess_lexer(code)
            detected_lang = lexer.name
            confidence = 60  # Low confidence when relying on lexer
        else:
            # Confidence increases with more keyword matches
            # Base of 70% + 5% per keyword match, capped at 99%
            confidence = min(99, 70 + (keyword_count * 5))
        
        return patterns.get(detected_lang, {}).get('description', detected_lang), confidence
    except:
        return "Unknown", 0

def extract_code_metrics(code):
    """Extract code metrics like lines, functions, classes, comments"""
    lines = code.strip().split('\n')
    num_lines = len(lines)
    
    # Count functions
    func_patterns = [
        r'def\s+\w+\s*\(',  # Python
        r'function\s+\w+\s*\(',  # JavaScript
        r'public\s+\w+\s+\w+\s*\(',  # Java
        r'void\s+\w+\s*\(',  # C++
    ]
    num_functions = sum(len(re.findall(pattern, code)) for pattern in func_patterns)
    
    # Count classes
    class_patterns = [
        r'class\s+\w+',  # Python/Java/C++
        r'interface\s+\w+',  # Java
    ]
    num_classes = sum(len(re.findall(pattern, code)) for pattern in class_patterns)
    
    # Count comments
    comment_lines = sum(1 for line in lines if line.strip().startswith(('#', '//', '/*', '*')))
    
    return {
        'lines': num_lines,
        'functions': num_functions,
        'classes': num_classes,
        'comments': comment_lines
    }

def generate_pdf_report(explanation, code, language, metrics):
    """Generate a professional PDF report"""
    try:
        # Create temporary PDF file
        temp_pdf = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf", mode='wb')
        pdf_path = temp_pdf.name
        temp_pdf.close()
        
        # Create PDF
        doc = SimpleDocTemplate(pdf_path, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
        story = []
        styles = getSampleStyleSheet()
        
        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#6366f1'),
            spaceAfter=30,
            alignment=1
        )
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#a855f7'),
            spaceAfter=12,
            spaceBefore=12
        )
        
        # Title
        story.append(Paragraph("AI Code Explainer Report", title_style))
        story.append(Spacer(1, 0.2*inch))
        
        # Metadata
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        metadata_style = styles['Normal']
        story.append(Paragraph(f"<b>Generated:</b> {timestamp}", metadata_style))
        story.append(Paragraph(f"<b>Language Detected:</b> {language}", metadata_style))
        story.append(Spacer(1, 0.15*inch))
        
        # Code Metrics
        story.append(Paragraph("Code Metrics", heading_style))
        metrics_data = [
            ["Metric", "Value"],
            ["Lines of Code", str(metrics['lines'])],
            ["Functions", str(metrics['functions'])],
            ["Classes", str(metrics['classes'])],
            ["Comment Lines", str(metrics['comments'])]
        ]
        metrics_table = Table(metrics_data, colWidths=[3*inch, 1.5*inch])
        metrics_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#6366f1')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('GRID', (0, 0), (-1, -1), 1, colors.grey)
        ]))
        story.append(metrics_table)
        story.append(Spacer(1, 0.2*inch))
        
        # Analysis
        story.append(Paragraph("Code Analysis", heading_style))
        # Convert markdown to plain text for PDF
        clean_explanation = re.sub(r'[#*`_]', '', explanation)
        story.append(Paragraph(clean_explanation, styles['Normal']))
        
        # Build PDF
        doc.build(story)
        return pdf_path
    except Exception as e:
        raise Exception(f"PDF generation failed: {str(e)}")

def generate_txt_report(explanation, code, language, metrics):
    """Generate a text file report"""
    try:
        temp_txt = tempfile.NamedTemporaryFile(delete=False, suffix=".txt", mode='w', encoding='utf-8')
        txt_path = temp_txt.name
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        report_content = f"""=====================================
AI CODE EXPLAINER REPORT
Generated: {timestamp}
=====================================

DETECTED LANGUAGE: {language}

CODE METRICS:
  Lines of Code: {metrics['lines']}
  Functions: {metrics['functions']}
  Classes: {metrics['classes']}
  Comment Lines: {metrics['comments']}

=====================================
CODE ANALYSIS
=====================================

{explanation}

=====================================
End of Report
"""
        
        temp_txt.write(report_content)
        temp_txt.close()
        return txt_path
    except Exception as e:
        raise Exception(f"Text file generation failed: {str(e)}")

def generate_markdown_report(explanation, code, language, metrics):
    """Generate a markdown file report"""
    try:
        temp_md = tempfile.NamedTemporaryFile(delete=False, suffix=".md", mode='w', encoding='utf-8')
        md_path = temp_md.name
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        report_content = f"""# AI Code Explainer Report

**Generated:** {timestamp}

**Detected Language:** {language}

## Code Metrics

| Metric | Value |
|--------|-------|
| Lines of Code | {metrics['lines']} |
| Functions | {metrics['functions']} |
| Classes | {metrics['classes']} |
| Comment Lines | {metrics['comments']} |

## Code Analysis

{explanation}
"""
        
        temp_md.write(report_content)
        temp_md.close()
        return md_path
    except Exception as e:
        raise Exception(f"Markdown file generation failed: {str(e)}")

def generate_report(explanation, code, language, complexity):
    """Generate downloadable report content"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    txt_report = f"""
=====================================
AI CODE EXPLAINER REPORT
Generated: {timestamp}
=====================================

DETECTED LANGUAGE: {language}
CODE LENGTH: {len(code)} characters

{explanation}

{complexity}

=====================================
End of Report
"""
    return txt_report

# --------------------------------------------------
# AI Function with Enhanced Features
# --------------------------------------------------
def explain_code(code, is_selection=False):
    if not code.strip():
        if is_selection:
            return "### 💡 Instruction\nNo code selected. Highlight 3-4 lines of code and try again."
        return "### ❌ Error\n**Please enter some code** to analyze. Paste your Python, Java, JavaScript, C++, or other code and try again."

    if not client:
        return "### ❌ API Configuration Error\n`HF_TOKEN` environment variable is not set. Please configure your Hugging Face API token in your `.env` file or settings and try again."

    try:
        # Detect language
        language, confidence = detect_language(code)
        if language == "Unknown":
            return f"### ⚠️ Warning\nCould not reliably detect the programming language. The analysis may be less accurate. Detected as: **{language}**"

        # Adjust prompt for selection analysis
        analysis_type = "selected code snippet" if is_selection else "code"
        
        prompt = f"""
You are an expert programming tutor and code analyst.

Analyze the following {language} {analysis_type} and provide a focused analysis in the exact format below:

## 📝 CODE SUMMARY
[1-2 sentences summarizing what this {analysis_type} does]

## 🔍 LINE-BY-LINE EXPLANATION
[Explain each line clearly, numbered]

## 💭 PURPOSE
[What is the purpose of this {analysis_type}?]

## ⏱️ COMPLEXITY ANALYSIS
Time Complexity: O(?)
Space Complexity: O(?)
[Brief explanation]

## 💡 IMPROVEMENT SUGGESTIONS
1. [First suggestion]
2. [Second suggestion]

## ✨ OPTIMIZED VERSION
[Show improved version]

## 🎯 RELATED INTERVIEW QUESTIONS
1. [Relevant interview question 1]
2. [Relevant interview question 2]

CODE:
```{language.lower()}
{code}
```
"""

        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful coding assistant and interview prep expert. Provide clear, structured explanations with markdown formatting. For code selections, be concise and focused."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.3,
            max_tokens=1500,
        )

        ai_response = response.choices[0].message.content
        
        # Apply syntax highlighting to code blocks
        highlighted_response = highlight_code_blocks(ai_response, language)
        
        # Add language detection header with selection indicator
        if is_selection:
            header = f"### 🔍 Selected Code Analysis\n**{language}** (Confidence: {confidence}%)\n\n---\n\n"
        else:
            header = f"### 🔎 Detected Language\n**{language}** (Confidence: {confidence}%)\n\n---\n\n"
        
        return header + highlighted_response

    except Exception as e:
        error_msg = str(e)
        if "connection" in error_msg.lower():
            return f"### ❌ API Connection Error\nFailed to connect to the AI service. Please check your internet connection and try again.\n\n**Details:** {error_msg}"
        else:
            return f"### ❌ Analysis Error\nAn unexpected error occurred while analyzing your code.\n\n**Details:** {error_msg}"

# --------------------------------------------------
# Gradio UI with custom styling and dark mode support
# --------------------------------------------------
custom_css = """
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap');

:root {
    --primary-color: #6366f1;
    --secondary-color: #a855f7;
    --bg-light: #ffffff;
    --text-light: #1f2937;
    --border-light: #e5e7eb;
}

body.dark-mode, .dark-mode .gradio-container {
    --bg-light: #1f2937;
    --text-light: #f3f4f6;
    --border-light: #374151;
}

body, .gradio-container {
    font-family: 'Outfit', sans-serif !important;
    color: var(--text-light);
}

.gradio-container {
    max-width: 1200px !important;
    margin: 40px auto !important;
    background: var(--bg-light);
}

.header-section {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 2rem;
    flex-wrap: wrap;
    gap: 1rem;
}

.main-title {
    flex: 1;
    min-width: 300px;
}

.main-title h1 {
    font-size: 2.5rem !important;
    font-weight: 800 !important;
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 0.5rem !important;
    letter-spacing: -0.025em;
}

.main-title p {
    color: #6b7280;
    font-size: 1.1rem;
    margin-top: 0;
}

.dark-mode .main-title p {
    color: #d1d5db;
}

.mode-toggle {
    display: flex;
    gap: 0.5rem;
}

.mode-btn {
    padding: 0.5rem 1rem !important;
    border-radius: 8px !important;
    border: 2px solid var(--border-light) !important;
    background: transparent !important;
    cursor: pointer;
    font-weight: 600;
    transition: all 0.2s ease;
}

.mode-btn.active {
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%) !important;
    color: white !important;
    border-color: #6366f1 !important;
}

.mode-btn:hover:not(.active) {
    border-color: #6366f1 !important;
    color: #6366f1;
}

.explain-btn, .copy-btn, .selection-btn {
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%) !important;
    color: white !important;
    border: none !important;
    transition: all 0.2s ease !important;
    font-weight: 600 !important;
    box-shadow: 0 4px 12px rgba(99, 102, 241, 0.25) !important;
}

.explain-btn:hover, .copy-btn:hover, .selection-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 20px rgba(99, 102, 241, 0.4) !important;
}

.selection-btn {
    background: linear-gradient(135deg, #8b5cf6 0%, #ec4899 100%) !important;
}

.control-buttons {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
    margin-top: 1rem;
}

.code-controls {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
}

.example-dropdown {
    background: var(--bg-light) !important;
    border: 2px solid var(--border-light) !important;
    border-radius: 8px !important;
}

.output-section {
    margin-top: 2rem;
    padding: 1.5rem;
    background: rgba(99, 102, 241, 0.05);
    border-radius: 12px;
    border: 2px solid var(--border-light);
}

.dark-mode .output-section {
    background: rgba(99, 102, 241, 0.1);
}

.footer-text {
    text-align: center;
    margin-top: 2rem;
    color: #6b7280;
    font-size: 0.9rem;
}

.dark-mode .footer-text {
    color: #d1d5db;
}
"""

def load_example(example_name):
    """Load example code from dropdown"""
    if example_name in EXAMPLE_CODES:
        return EXAMPLE_CODES[example_name]
    return ""

def create_download_file(explanation, code, format_type):
    """Create and return download file path based on format"""
    if not explanation or not code:
        return None
    
    try:
        language, _ = detect_language(code)
        metrics = extract_code_metrics(code)
        
        if format_type == "PDF":
            return generate_pdf_report(explanation, code, language, metrics)
        elif format_type == "Text":
            return generate_txt_report(explanation, code, language, metrics)
        else:  # Markdown
            return generate_markdown_report(explanation, code, language, metrics)
    except Exception as e:
        raise Exception(f"Download generation failed: {str(e)}")

def display_code_metrics(code):
    """Display code metrics in a formatted way"""
    if not code.strip():
        return "### 📊 Code Metrics\nEnter some code to see metrics."
    
    metrics = extract_code_metrics(code)
    return f"""### 📊 Code Metrics

| Metric | Value |
|--------|-------|
| Lines of Code | {metrics['lines']} |
| Functions | {metrics['functions']} |
| Classes | {metrics['classes']} |
| Comment Lines | {metrics['comments']} |"""

def extract_lines_from_code(full_code, start_line, end_line):
    """Extract specific lines from code based on line numbers"""
    if not full_code or not full_code.strip():
        return "### ⚠️ Error\nNo code provided. Please paste code in the main editor first."
    
    try:
        lines = full_code.split('\n')
        total_lines = len(lines)
        
        # Validate line numbers
        if start_line < 1:
            return f"### ⚠️ Error\nStart line must be at least 1. You entered {start_line}."
        if end_line > total_lines:
            return f"### ⚠️ Error\nEnd line cannot exceed total lines ({total_lines}). You entered {end_line}."
        if start_line > end_line:
            return f"### ⚠️ Error\nStart line ({start_line}) cannot be greater than end line ({end_line})."
        
        # Extract lines (convert 1-indexed to 0-indexed)
        extracted = '\n'.join(lines[start_line-1:end_line])
        
        if not extracted.strip():
            return "### ⚠️ Error\nExtracted code is empty. Check your line numbers."
        
        return extracted
    except Exception as e:
        return f"### ❌ Error\nFailed to extract lines: {str(e)}"

def explain_code_with_comparison(code, is_selection=False):
    """
    Explain code and return analysis plus original/optimized code for comparison.
    Returns: (analysis_text, original_code, optimized_code)
    """
    # Get the analysis
    analysis = explain_code(code, is_selection)
    
    # Detect language for code display
    language, _ = detect_language(code)
    
    # Extract optimized code
    optimized = extract_optimized_code_from_response(analysis, language)
    
    return analysis, code, optimized

def explain_lines_with_comparison(full_code, start_line, end_line):
    """Extract and explain specific lines with comparison"""
    extracted_code = extract_lines_from_code(full_code, start_line, end_line)
    
    # Check if extraction was successful
    if extracted_code.startswith("###"):
        return extracted_code, full_code, ""
    
    # Explain the extracted code and get comparison
    return explain_code_with_comparison(extracted_code, is_selection=True)

def explain_selection_with_comparison(full_code):
    """Explain selected code with comparison"""
    code = full_code.strip()
    if not code:
        return "### 💡 No Selection\nHighlight 3-4 lines of code in the editor and click 'Explain Selection' to get focused analysis.", full_code, ""
    
    return explain_code_with_comparison(code, is_selection=True)

def extract_optimized_code_from_response(ai_response, language="python"):
    """
    Extract optimized code from AI response.
    Looks for '## ✨ OPTIMIZED VERSION' section and extracts code block.
    """
    try:
        # Find the optimized version section
        if "OPTIMIZED VERSION" in ai_response or "optimized version" in ai_response.lower():
            # Split by the optimized section header
            parts = re.split(r'##\s*✨\s*OPTIMIZED VERSION', ai_response, flags=re.IGNORECASE)
            if len(parts) > 1:
                optimized_section = parts[1]
                
                # Extract code block from the section
                code_match = re.search(r'```(?:\w+)?\n(.*?)\n```', optimized_section, re.DOTALL)
                if code_match:
                    return code_match.group(1).strip()
        
        return ""
    except Exception as e:
        return ""

def highlight_code_blocks(markdown_text, language_hint="python"):
    """
    Add syntax highlighting to code blocks in markdown response.
    Converts ```language code ``` blocks to highlighted HTML.
    """
    try:
        # Pattern to match markdown code blocks: ```language ... ```
        pattern = r'```(\w+)?\n(.*?)\n```'
        
        def replace_code_block(match):
            lang = match.group(1) or language_hint
            code = match.group(2)
            
            try:
                # Get lexer for the language
                lexer = get_lexer_by_name(lang)
            except:
                # Fall back to plain text if language not recognized
                lexer = get_lexer_by_name('text')
            
            # Generate highlighted HTML with dark theme
            formatter = HtmlFormatter(
                style='monokai',
                noclasses=True,
                full=False,
                linenos=False,
                wrapcode=True
            )
            
            highlighted = highlight(code, lexer, formatter)
            
            # Wrap in a styled div for better appearance
            styled_html = f"""
<pre style="padding:10px;">
{code}
</pre>
"""
            return styled_html
        
        # Apply highlighting to all code blocks
        result = re.sub(pattern, replace_code_block, markdown_text, flags=re.DOTALL)
        return result
    except Exception as e:
        # If highlighting fails, return original text
        return markdown_text

# --------------------------------------------------
# Gradio UI with custom styling and dark mode support
# --------------------------------------------------
custom_css = """
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap');

:root {
    --primary-color: #6366f1;
    --secondary-color: #a855f7;
    --bg-light: #ffffff;
    --text-light: #1f2937;
    --border-light: #e5e7eb;
}

body.dark-mode, .dark-mode .gradio-container {
    --bg-light: #1f2937;
    --text-light: #f3f4f6;
    --border-light: #374151;
}

body, .gradio-container {
    font-family: 'Outfit', sans-serif !important;
    color: var(--text-light);
}

.gradio-container {
    max-width: 1200px !important;
    margin: 40px auto !important;
    background: var(--bg-light);
}

.header-section {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 2rem;
    flex-wrap: wrap;
    gap: 1rem;
}

.main-title {
    flex: 1;
    min-width: 300px;
}

.main-title h1 {
    font-size: 2.5rem !important;
    font-weight: 800 !important;
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 0.5rem !important;
    letter-spacing: -0.025em;
}

.main-title p {
    color: #6b7280;
    font-size: 1.1rem;
    margin-top: 0;
}

.dark-mode .main-title p {
    color: #d1d5db;
}

.mode-toggle {
    display: flex;
    gap: 0.5rem;
}

.mode-btn {
    padding: 0.5rem 1rem !important;
    border-radius: 8px !important;
    border: 2px solid var(--border-light) !important;
    background: transparent !important;
    cursor: pointer;
    font-weight: 600;
    transition: all 0.2s ease;
}

.mode-btn.active {
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%) !important;
    color: white !important;
    border-color: #6366f1 !important;
}

.mode-btn:hover:not(.active) {
    border-color: #6366f1 !important;
    color: #6366f1;
}

.explain-btn, .copy-btn, .selection-btn {
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%) !important;
    color: white !important;
    border: none !important;
    transition: all 0.2s ease !important;
    font-weight: 600 !important;
    box-shadow: 0 4px 12px rgba(99, 102, 241, 0.25) !important;
}

.explain-btn:hover, .copy-btn:hover, .selection-btn:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 20px rgba(99, 102, 241, 0.4) !important;
}

.selection-btn {
    background: linear-gradient(135deg, #8b5cf6 0%, #ec4899 100%) !important;
}

.control-buttons {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
    margin-top: 1rem;
}

.code-controls {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
}

.example-dropdown {
    background: var(--bg-light) !important;
    border: 2px solid var(--border-light) !important;
    border-radius: 8px !important;
}

.output-section {
    margin-top: 2rem;
    padding: 1.5rem;
    background: rgba(99, 102, 241, 0.05);
    border-radius: 12px;
    border: 2px solid var(--border-light);
}

.dark-mode .output-section {
    background: rgba(99, 102, 241, 0.1);
}

.footer-text {
    text-align: center;
    margin-top: 2rem;
    color: #6b7280;
    font-size: 0.9rem;
}

.dark-mode .footer-text {
    color: #d1d5db;
}
"""

with gr.Blocks(theme=gr.themes.Soft(primary_hue="indigo", secondary_hue="violet", neutral_hue="slate"), css=custom_css, title="AI Code Explainer") as demo:
    
    with gr.Row():
        with gr.Column(scale=3):
            gr.HTML(
                """
                <div class="main-title">
                    <h1>💻 AI Code Explainer</h1>
                    <p>Professional code analysis powered by AI. Get explanations, complexity analysis, optimization suggestions, and interview questions.</p>
                </div>
                """
            )
        with gr.Column(scale=1):
            gr.HTML(
                """
                <div class="mode-toggle">
                    <button class="mode-btn active" onclick="document.body.classList.remove('dark-mode'); localStorage.setItem('theme', 'light')">☀️ Light</button>
                    <button class="mode-btn" onclick="document.body.classList.add('dark-mode'); localStorage.setItem('theme', 'dark')">🌙 Dark</button>
                </div>
                """
            )
    
    gr.HTML("<hr style='margin: 2rem 0;'>")
    
    # Example codes selector
    with gr.Row():
        with gr.Column():
            example_dropdown = gr.Dropdown(
                label="📚 Load Example Code",
                choices=list(EXAMPLE_CODES.keys()),
                elem_classes=["example-dropdown"]
            )
    
    with gr.Row():
        with gr.Column(scale=1):
            code_input = gr.Code(
                label="Paste Your Code Here",
                language="python",
                lines=18,
                value="def add(a, b):\n    return a + b\n\nprint(add(5, 3))"
            )
            
            # Code metrics display
            metrics_output = gr.Markdown(
                label="Code Metrics",
                value="### 📊 Code Metrics\nEnter some code to see metrics."
            )
            
            with gr.Row():
                explain_btn = gr.Button("🚀 Explain Code", elem_classes=["explain-btn"], scale=2)
                copy_output_btn = gr.Button("📋 Copy", elem_classes=["copy-btn"], scale=1)
            
            with gr.Row():
                selection_btn = gr.Button("🔍 Explain Selection", elem_classes=["selection-btn"], scale=1)
                gr.HTML("")  # Spacer
            
            # Line-based extraction
            with gr.Row():
                start_line = gr.Number(
                    label="Start Line",
                    value=1,
                    precision=0,
                    minimum=1,
                    scale=1
                )
                end_line = gr.Number(
                    label="End Line",
                    value=5,
                    precision=0,
                    minimum=1,
                    scale=1
                )
                extract_btn = gr.Button("📍 Explain Lines", elem_classes=["selection-btn"], scale=1)
            
        with gr.Column(scale=1):
            output = gr.Markdown(
                label="Analysis Result",
                value="*Paste code and click 'Explain Code' to get a comprehensive analysis with complexity analysis, improvements, and interview questions...*"
            )
    
    # Side-by-side code comparison section
   
    
    # Event handlers
    example_dropdown.change(
        fn=load_example,
        inputs=example_dropdown,
        outputs=code_input
    )
    
    # Update metrics when code changes
    code_input.change(
        fn=display_code_metrics,
        inputs=code_input,
        outputs=metrics_output
    )
    
    # Explain code with loading spinner
    explain_btn.click(
    fn=explain_code,
    inputs=code_input,
    outputs=output,
    show_progress="full"
)
    # Explain selected code snippet
    def get_selected_and_explain(full_code):
        """Get selected text via JavaScript and explain it"""
        # This will capture selection from the code editor
        return explain_selection_with_comparison(full_code)
    
    selection_btn.click(
    fn=explain_code,
    inputs=code_input,
    outputs=output,
)
    
    # Explain specific lines by line numbers
    extract_btn.click(
    fn=lambda code, start, end: explain_code(
        extract_lines_from_code(code, start, end),
        is_selection=True
    ),
    inputs=[code_input, start_line, end_line],
    outputs=output,
)
    # Copy to clipboard
    copy_output_btn.click(
        fn=lambda x: x,
        inputs=output,
        outputs=None,
        js="(text) => { navigator.clipboard.writeText(text); alert('✅ Copied to clipboard!'); }"
    )
    
    gr.HTML(
        """
        <div class="footer-text">
            <p>💡 <strong>Tip:</strong> This tool helps understand code, prepare for interviews, and identify optimization opportunities.</p>
            <p style="margin-top: 1rem; font-size: 0.85rem; opacity: 0.7;">Powered by Hugging Face | Built with Gradio</p>
        </div>
        """
    )

# --------------------------------------------------
# Launch App
# --------------------------------------------------
if __name__ == "__main__":
    demo.launch()
