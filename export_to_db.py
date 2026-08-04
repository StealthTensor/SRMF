#!/usr/bin/env python3
"""
Convert scraped JSON data to SQLite Database for easier querying.
"""

import json
import sqlite3
import argparse
import os

def export_to_sqlite(json_path, db_path):
    if not os.path.exists(json_path):
        print(f"Error: Could not find {json_path}")
        return

    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS faculty (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        designation TEXT,
        specialization TEXT,
        phone TEXT,
        email TEXT,
        department TEXT,
        college TEXT,
        campus TEXT,
        experience TEXT,
        research_interest TEXT,
        bio TEXT,
        profile_url TEXT,
        photo_url TEXT,
        linkedin TEXT,
        google_scholar TEXT,
        scopus TEXT,
        researchgate TEXT,
        orcid TEXT,
        education_json TEXT,
        publications TEXT,
        awards TEXT,
        workshops TEXT,
        work_experience TEXT,
        memberships TEXT,
        responsibilities TEXT
    )
    ''')

    # Clear existing data
    cursor.execute('DELETE FROM faculty')

    count = 0
    for row in data:
        social = row.get("social_links", {})
        edu = row.get("education", [])
        
        cursor.execute('''
        INSERT INTO faculty (
            name, designation, specialization, phone, email, 
            department, college, campus, experience, research_interest, 
            bio, profile_url, photo_url, linkedin, google_scholar, 
            scopus, researchgate, orcid, education_json, publications, 
            awards, workshops, work_experience, memberships, responsibilities
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            row.get("name"), row.get("designation"), row.get("specialization"), 
            row.get("phone"), row.get("email"), row.get("department"), 
            row.get("college"), row.get("campus"), row.get("experience"), 
            row.get("research_interest"), row.get("bio"), row.get("profile_url"), 
            row.get("photo_url"), social.get("linkedin"), social.get("google_scholar"), 
            social.get("scopus"), social.get("researchgate"), social.get("orcid"), 
            json.dumps(edu, ensure_ascii=False) if isinstance(edu, list) else "",
            row.get("publications"), row.get("awards"), row.get("workshops"), 
            row.get("work_experience"), row.get("memberships"), row.get("responsibilities")
        ))
        count += 1

    conn.commit()
    conn.close()
    print(f"Successfully exported {count} records to {db_path}")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Export JSON to SQLite DB")
    parser.add_argument('--input', default='output/faculty_data.json', help='Input JSON file')
    parser.add_argument('--output', default='output/faculty_data.db', help='Output SQLite database file')
    args = parser.parse_args()
    
    export_to_sqlite(args.input, args.output)
