// Where the island goes for each case it's given (free-place.ts), as test_island_way.py asks. The cases come in as JSON
import fs from 'node:fs'
const { freePlace } = await import('file:///' + process.argv[2].replaceAll('\\', '/'))
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(({ island, screen, spots, at }) => freePlace(island, screen, spots, at))))
