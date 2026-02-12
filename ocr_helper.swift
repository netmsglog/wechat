// Swift Vision OCR helper for macOS
// Compile: swiftc -O -o ocr_helper_bin ocr_helper.swift
// Usage: ./ocr_helper_bin <image_path> [languages]
// Output: JSON array of {text, x, y, width, height, confidence}

import Foundation
import Vision
import AppKit

struct OCRResult: Codable {
    let text: String
    let x: Double
    let y: Double
    let width: Double
    let height: Double
    let confidence: Float
}

func performOCR(imagePath: String, languages: [String]) -> [OCRResult] {
    guard let image = NSImage(contentsOfFile: imagePath) else {
        fputs("Error: Cannot load image: \(imagePath)\n", stderr)
        return []
    }

    guard let cgImage = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        fputs("Error: Cannot convert to CGImage\n", stderr)
        return []
    }

    let imageWidth = Double(cgImage.width)
    let imageHeight = Double(cgImage.height)

    var results: [OCRResult] = []
    let semaphore = DispatchSemaphore(value: 0)

    let request = VNRecognizeTextRequest { request, error in
        defer { semaphore.signal() }

        if let error = error {
            fputs("OCR Error: \(error.localizedDescription)\n", stderr)
            return
        }

        guard let observations = request.results as? [VNRecognizedTextObservation] else {
            return
        }

        for observation in observations {
            guard let candidate = observation.topCandidates(1).first else { continue }

            // Vision coordinates: origin at bottom-left, normalized 0-1
            // Convert to pixel coordinates with origin at top-left
            let bbox = observation.boundingBox
            let x = bbox.origin.x * imageWidth
            let y = (1.0 - bbox.origin.y - bbox.size.height) * imageHeight
            let w = bbox.size.width * imageWidth
            let h = bbox.size.height * imageHeight

            let result = OCRResult(
                text: candidate.string,
                x: x,
                y: y,
                width: w,
                height: h,
                confidence: candidate.confidence
            )
            results.append(result)
        }
    }

    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true

    if #available(macOS 12.0, *) {
        // Check available languages and filter
        let supportedLanguages = try? request.supportedRecognitionLanguages()
        var validLanguages: [String] = []
        for lang in languages {
            if supportedLanguages?.contains(lang) == true {
                validLanguages.append(lang)
            }
        }
        if !validLanguages.isEmpty {
            request.recognitionLanguages = validLanguages
        }
    } else {
        request.recognitionLanguages = languages
    }

    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    do {
        try handler.perform([request])
    } catch {
        fputs("Handler error: \(error.localizedDescription)\n", stderr)
    }

    semaphore.wait()

    // Sort by Y position (top to bottom)
    results.sort { $0.y < $1.y }

    return results
}

// Main
let args = CommandLine.arguments
guard args.count >= 2 else {
    fputs("Usage: ocr_helper_bin <image_path> [lang1,lang2,...]\n", stderr)
    exit(1)
}

let imagePath = args[1]
let languages: [String]
if args.count >= 3 {
    languages = args[2].components(separatedBy: ",")
} else {
    languages = ["zh-Hans", "en"]
}

let results = performOCR(imagePath: imagePath, languages: languages)

let encoder = JSONEncoder()
encoder.outputFormatting = .prettyPrinted
if let jsonData = try? encoder.encode(results),
   let jsonString = String(data: jsonData, encoding: .utf8) {
    print(jsonString)
} else {
    print("[]")
}
