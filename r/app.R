# Alpenwerk AP inbox in R Shiny.
# Needs: install.packages("shiny")
# Run from the repo root: shiny::runApp("r")

library(shiny)

csv_path <- ".demo-output/exceptions.csv"

ui <- page_sidebar(
  title = "Alpenwerk AP inbox (R)",
  sidebar = sidebar(
    selectInput("reason", "Reason", choices = c("all")),
    helpText("Reads parked rows from .demo-output/exceptions.csv.")
  ),
  tableOutput("parked")
)

server <- function(input, output, session) {
  parked <- reactive({
    if (!file.exists(csv_path)) {
      return(data.frame(note = "run python -m document_to_erp demo --export-exceptions first"))
    }
    read.csv(csv_path, stringsAsFactors = FALSE)
  })

  observe({
    rows <- parked()
    if ("reason" %in% names(rows)) {
      updateSelectInput(session, "reason", choices = c("all", sort(unique(rows$reason))))
    }
  })

  output$parked <- renderTable({
    rows <- parked()
    if (!("reason" %in% names(rows))) {
      return(rows)
    }
    if (!identical(input$reason, "all")) {
      rows <- rows[rows$reason == input$reason, , drop = FALSE]
    }
    rows
  })
}

shinyApp(ui, server)
