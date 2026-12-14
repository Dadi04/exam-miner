# Exam Miner

> **Status:** Early Development (Work in Progress)

**Exam Miner** is a subject-agnostic tool for extracting, classifying, solving and compiling university exam problems from scattered PDFs and images into clean, topic-organized study PDFs.

---

## Why This Project Exists

Preparing for university exams often involves going through years of unstructured exam archives (midterm tests, final exam papers and scanned documents) and manually organizing problems by topic. Exam Miner aims to simplify this process by automating the workflow, from raw exam files to categorized, study-ready PDFs.

The inspiration for this project came from [siwiki/OS-kolokvijumi](https://github.com/siwiki/OS-kolokvijumi), which categorizes past Operating Systems (OS1 & OS2) midterm problems by topic. I initially envisioned applying a similar approach to Concurrent and Distributed Programming (KDP), but during the planning phase, decided to generalize the concept beyond a single course.

As a result, Exam Miner is designed as a subject-agnostic tool. Each course can be configured independently through a YAML file defining its folder structure and topic hierarchy.

## Planned Workflow

1. **Ingest** - Scan configured exam directories (PDFs/images), track files by hash and avoid reprocessing.
2. **Extract** - Use a multimodal LLM to split raw exam pages into individual problems with metadata (number, part, points).
3. **Classify** - Map each problem to a subject's custom area/subarea hierarchy with a confidence score and reasoning.
4. **Human-in-the-Loop Review** - Flag low-confidence classifications or solutions for manual verification and approval.
5. **Solve & Match** - Generate solutions or link existing solution files.
6. **Compile** - Render structured, topic-grouped problem sets into clean PDFs for studying.

---

## Prerequisites

- **Python 3.14+**
- **Git**
- **Google Gemini API key** (required once LLM extraction/classification/solving adapters are connected)

---

## Getting Started

### 1. Clone the Repository

```cmd
git clone <your-repo-url>
cd exam-miner
```

### 2. Create and Activate a Virtual Environment

```cmd
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install Dependencies

Install the package in editable mode along with development dependencies:

```cmd
pip install -e ".[dev]"
```

### 4. Configure Environment Variables

Copy the example environment file:

```cmd
copy .env.example .env
```

Edit `.env` with your credentials and preferred models:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_EXTRACT_MODEL=gemini-3.5-flash-lite
GEMINI_CLASSIFY_MODEL=gemini-3.5-flash-lite
GEMINI_SOLVE_MODEL=gemini-3.8-flash

GEMINI_EXTRACT_RPM=15
GEMINI_CLASSIFY_RPM=15
GEMINI_SOLVE_RPM=5
```

### 5. Configure a Subject

Subjects are defined in YAML files inside the `subjects/` directory (see `subjects/kdp.yaml` as a reference). Each file specifies:

- Subject metadata (`id`, `name`, `language`, `confidence_threshold`)
- Input paths for exams, solutions, and study materials (plus exclude patterns)
- Topic hierarchy (`hierarchy` -> areas -> subareas with descriptions)

## Usage

```cmd
exam-miner --help

exam-miner ingest kdp
exam-miner extract kdp --limit 5
exam-miner classify kdp --limit 10
exam-miner status kdp
exam-miner render kdp
```