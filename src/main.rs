//! Retrieval only. The scorer never passes gold labels to this process.
use llm_kg::{PassageIndex, ReportIndex, ReportPassage};
use std::io::{self, BufRead};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let report = std::env::args().nth(1).as_deref() == Some("--report");
    for line in io::stdin().lock().lines() {
        if report {
            let (query, passages): (String, Vec<ReportPassage>) = serde_json::from_str(&line?)?;
            let index = ReportIndex::new(&passages)?;
            println!("{}", serde_json::to_string(&index.search(&query, 5))?);
            continue;
        }
        let (query, passages): (String, Vec<String>) = serde_json::from_str(&line?)?;
        let index = PassageIndex::new(&passages);
        let ids: Vec<usize> = index
            .search(&query, &[], 5)
            .into_iter()
            .map(|row| row.0)
            .collect();
        println!("{}", serde_json::to_string(&ids)?);
    }
    Ok(())
}
