/** Offers a file the API returned as a browser download. */
export function saveFile(file: Blob, name: string): void {
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  // The download has its own reference to the data by the next task.
  setTimeout(() => {
    URL.revokeObjectURL(url)
  }, 0)
}
